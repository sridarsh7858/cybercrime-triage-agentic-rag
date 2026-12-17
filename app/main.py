"""FastAPI entry point.

    uv run uvicorn app.main:app --reload --port 8000
    open http://localhost:8000/docs

Endpoints
  GET  /health                     liveness + which components are loaded
  POST /api/v1/analyze             multipart: query (text) and/or file (screenshot),
                                   optional intent=complaint, origin=scam_check
  POST /api/v1/analyze/json        {"text": "...", "intent": null} (scripts, tests, curl)
  POST /api/v1/scam/convert        {"message", "answers"} after a scam check:
                                   no engagement -> scam report saved (Chakshu advice);
                                   engaged -> a complaint DRAFT for the user to confirm
  GET  /api/v1/cases               stored complaints + scam reports (cyber cell)
  GET  /api/v1/cases/{id}/linked   linked cases: shared identifiers / similar text
  GET  /api/v1/taxonomy            the 29 labels with descriptions

A complaint is saved to the case store (config.CASES_FILE) and returned with
`case_id` and `linked_cases`.

The pipeline is synchronous (Ollama + CPU models), so it runs in a worker
thread and never blocks the event loop. Components load on the first request;
set WARMUP=1 to load them at startup instead (slower start, fast first answer).
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app import config, taxonomy

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_TEXT_CHARS = 20_000

def _run(text: str, intent: str | None = None) -> dict:
    from app.pipeline.graph import run
    return run(text, intent=intent)


def _file_case(out: dict, origin: str) -> dict:
    """Save a complaint to the case store and attach its linked cases."""
    from app.services import cases
    if out.get("intent") != "complaint":
        return out
    ids = (out.get("facts") or {}).get("identifiers") or out.get("identifiers") or {}
    rec = cases.save(kind="complaint", text=out.get("clean_text") or out.get("text") or "",
                     identifiers=ids, label=(out.get("classification") or {}).get("label"),
                     priority=(out.get("summary") or {}).get("priority"), origin=origin)
    out["case_id"] = rec["id"]
    out["linked_cases"] = cases.linked(rec["id"])
    return out


def _check_intent(intent: str | None) -> str | None:
    if intent in (None, ""):
        return None
    if intent != "complaint":
        raise HTTPException(400, "intent may only be 'complaint' (to file a confirmed draft)")
    return intent


@asynccontextmanager
async def lifespan(_app):
    if os.getenv("WARMUP") == "1":
        await run_in_threadpool(_run, "hello")
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Cybercrime Triage AI (Phase 2)",
    version="2.0.0",
    description="The model classifies. The playbooks prescribe. LangGraph pipeline: route -> "
                "small talk | help (RAG over playbooks) | scam check (warning signs + RAG over scam "
                "patterns, convert to complaint) | complaint (TF-IDF+LogReg label -> fact form -> "
                "cited playbook steps -> priority + officer note -> linked cases).",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    from pathlib import Path
    return {"status": "ok", "llm_provider": config.LLM_PROVIDER, "llm_model": config.OLLAMA_MODEL,
            "classifier": config.CLASSIFIER, "classifier_run": config.CLASSIFIER_RUN,
            "triage_mode": config.TRIAGE_MODE, "triage_rerank": config.TRIAGE_RERANK,
            "similar_cases": config.SIMILAR_CASES,
            "retrieval_mode": config.RETRIEVE_MODE,
            "index_ready": (Path(config.INDEX_DIR) / "manifest.json").exists()}


@app.get("/api/v1/taxonomy")
def get_taxonomy() -> dict:
    return {"categories": taxonomy.CATEGORIES, "labels": taxonomy.LABELS}


class AnalyzeIn(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    intent: str | None = None
    origin: str = "direct"


@app.post("/api/v1/analyze/json")
async def analyze_json(body: AnalyzeIn) -> dict:
    out = await run_in_threadpool(_run, body.text, _check_intent(body.intent))
    return await run_in_threadpool(_file_case, out, body.origin)


@app.post("/api/v1/analyze")
async def analyze(query: str | None = Form(None), file: UploadFile | None = File(None),
                  intent: str | None = Form(None), origin: str = Form("direct")) -> dict:
    intent = _check_intent(intent)
    text = (query or "").strip()
    ocr_text = ""
    if file is not None:
        if file.content_type and not file.content_type.startswith("image/"):
            raise HTTPException(415, f"unsupported file type {file.content_type!r}; upload an image")
        data = await file.read()
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "image larger than 10 MB")
        from app.services.ocr import image_to_text
        try:
            ocr_text = await run_in_threadpool(image_to_text, data)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
    full = "\n".join(t for t in (text, ocr_text) if t).strip()
    if not full:
        raise HTTPException(400, "send a text 'query' or a screenshot 'file'")
    out = await run_in_threadpool(_run, full[:MAX_TEXT_CHARS], intent)
    out["ocr_text"] = ocr_text
    return await run_in_threadpool(_file_case, out, origin)


class ConvertIn(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    answers: dict = Field(default_factory=dict)


@app.post("/api/v1/scam/convert")
async def scam_convert(body: ConvertIn) -> dict:
    from app.services import cases, scam
    try:
        answers = scam.ScamAnswers.model_validate(body.answers)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    out = await run_in_threadpool(scam.convert, body.message, answers)
    if out["action"] == "report_only":
        rec = cases.save(kind="scam_report", text=body.message,
                         identifiers=scam.message_identifiers(body.message).model_dump(),
                         origin="scam_check")
        out["case_id"] = rec["id"]
        out["linked_cases"] = cases.linked(rec["id"])
    return out


@app.get("/api/v1/cases")
def list_cases(kind: str | None = None) -> dict:
    from app.services import cases
    items = [c for c in cases.all_cases() if kind is None or c["kind"] == kind]
    return {"cases": items[::-1]}


@app.get("/api/v1/cases/{case_id}/linked")
def linked_cases(case_id: str) -> dict:
    from app.services import cases
    if cases.get(case_id) is None:
        raise HTTPException(404, "unknown case id")
    return {"case_id": case_id, "linked_cases": cases.linked(case_id)}
