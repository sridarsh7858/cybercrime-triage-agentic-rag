"""RAG triage (R3): the answer the citizen and the cyber-cell officer get for a complaint.

    complaint + crime label
      1. UNDERSTAND  LLM reads the complaint -> short summary, money lost?, when, platforms,
                     what the victim already did, and a clean English SEARCH QUERY.
                     (Identifiers - UPI, phone, URL... - come from regex in the sanitize
                     node: an LLM can change one character of a UPI ID, regex cannot.)
      2. RETRIEVE    hybrid search (BM25 + vectors, RRF) over the playbook steps (only steps
                     whose crime types cover the label) and over the official documents,
                     pool of TRIAGE_POOL -> cross-encoder RERANK -> top TRIAGE_STEPS / TRIAGE_DOCS.
      3. WRITE       LLM writes the answer ONLY from the retrieved passages; every sentence
                     must cite passage ids. The JSON schema makes the cite field an enum of
                     the retrieved ids, so the model cannot cite anything else.
      4. GUARD       code, after the LLM:
                       - a sentence without a citation is dropped
                       - a sentence with a number that is in neither the complaint nor its
                         cited passages is dropped (no invented phone numbers, amounts, dates)
                       - safety rules (app/data/safety_rules.json): a required step the answer
                         left out is added word for word; a forbidden step is removed
                       - fewer than 2 sentences left, or the LLM failed -> the retrieved steps
                         are shown word for word (safe fallback)

No action is invented: every action sentence points at an official, cited playbook step,
and the step list shown under the answer is exactly what was retrieved.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, create_model

from app import config, taxonomy
from app.services import knowledge as kb_mod
from app.services import playbooks as pb_mod
from app.services.llm import LLMError, chat_json

PHASE_ORDER = {"immediate": 0, "within_24h": 1, "follow_up": 2}


# --------------------------------------------------------------------------- #
# 1. Understand
# --------------------------------------------------------------------------- #
class Understanding(BaseModel):
    summary: str = Field(description="1-2 sentences: what happened, facts from the complaint only")
    money_lost: Literal["yes", "no", "unknown"]
    when: Literal["today_or_yesterday", "this_week", "older", "unknown"]
    how_contacted: str = Field(description="how the offender reached the victim, '' if not said")
    platforms: list[str] = Field(description="apps / websites / banks named in the complaint")
    already_done: list[str] = Field(description="what the victim already did, e.g. called bank")
    tactics: list[str] = Field(description="how the offender operated, e.g. fake KYC link, OTP asked")
    search_query: str = Field(description="English search query for official advice")


UNDERSTAND_SYSTEM = """You read a cybercrime complaint from India (often Hinglish, messy) and describe it for a search system.
Answer in JSON with exactly these keys:
- summary: 1-2 plain English sentences: what happened. Only facts written in the complaint.
- money_lost: "yes" only if the complaint says money left the victim's account or was paid; "no" if it says no money was lost; otherwise "unknown".
- when: "today_or_yesterday", "this_week", "older" or "unknown" (only from time words in the complaint).
- how_contacted: how the offender first reached the victim (phone call, SMS, WhatsApp, Instagram, email, website, app...), "" if not said.
- platforms: apps, websites, wallets or banks named in the complaint ([] if none).
- already_done: things the victim says they already did (e.g. "called bank", "blocked card", "called 1930"), [] if none.
- tactics: how the offender operated (e.g. "fake customer care", "asked for OTP", "fake KYC link", "threatened to leak photos"), [] if none.
- search_query: one English line describing the crime and the key facts, to search official advice (e.g. "UPI fraud money lost through fake customer care link, need to block and recover money").
Never invent names, numbers, amounts or dates."""


RECENT_WORDS = re.compile(r"\b(today|yesterday|tonight|this morning|last night|just now|an hour ago|"
                          r"few hours ago|aaj|kal raat|abhi)\b")


def understand(text: str, label: str, *, llm=chat_json) -> dict:
    user = f"Crime type (from the classifier): {label} - {taxonomy.LABELS.get(label, '')}\n\nComplaint:\n<<<\n{text}\n>>>"
    try:
        u = llm(UNDERSTAND_SYSTEM, user, Understanding, max_tokens=350)
        out = u.model_dump()
        low = text.lower()
        # grounding: a platform the complaint never names is dropped
        out["platforms"] = [p for p in out["platforms"] if p and p.lower() in low]
        # grounding: "when" decides the golden-hour priority, so an explicit time word wins
        if RECENT_WORDS.search(low):
            out["when"] = "today_or_yesterday"
        elif out["when"] == "today_or_yesterday":
            out["when"] = "unknown"  # the LLM said recent but the complaint has no time word
        out["source"] = "llm"
    except LLMError as e:
        out = {"summary": "", "money_lost": "unknown", "when": "unknown", "how_contacted": "",
               "platforms": [], "already_done": [], "tactics": [],
               "search_query": "", "source": "fallback", "error": str(e)}
    if not out["search_query"].strip():
        out["search_query"] = f"{taxonomy.LABELS.get(label, label)} {text[:300]}"
    return out


# --------------------------------------------------------------------------- #
# 2. Retrieve (hybrid -> rerank)
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def _reranker():
    from app.services.rerank import CrossEncoderReranker
    return CrossEncoderReranker()


def _query(u: dict, label: str) -> str:
    parts = [u.get("search_query") or "", taxonomy.LABELS.get(label, "").split(":")[0]]
    if u.get("money_lost") == "yes":
        parts.append("money lost, recover money, report fraud")
    parts += u.get("tactics") or []
    return ". ".join(p for p in parts if p)


def _excluded(step_id: str, label: str) -> bool:
    step = next((s for s in pb_mod.default().steps if s.id == step_id), None)
    return bool(step and any(pb_mod.pattern_matches(p, label) for p in step.exclude_labels))


def retrieve(u: dict, labels: list[str], audience: kb_mod.Audience, *, kb=None,
             rerank: bool | None = None) -> dict:
    kb = kb or kb_mod.default()
    rerank = config.TRIAGE_RERANK if rerank is None else rerank
    q = _query(u, labels[0])
    pool = config.TRIAGE_POOL
    steps = [p for p in kb.search(q, collection="steps", audience=audience, k=pool, labels=labels)
             if p.audience == audience and not _excluded(p.id, labels[0])]
    docs = kb.search(q, collection="docs", audience=audience, k=pool)
    reranked = False
    if rerank and (steps or docs):
        try:
            rr = _reranker()
            for group in (steps, docs):
                if group:
                    for p, s in zip(group, rr(q, [p.text for p in group])):
                        p.score = float(s)
                    group.sort(key=lambda p: -(p.score or 0))
            reranked = True
        except Exception:  # noqa: BLE001 - reranker missing: keep the hybrid order
            pass
    return {"query": q, "steps": steps[:config.TRIAGE_STEPS], "docs": docs[:config.TRIAGE_DOCS],
            "reranked": reranked, "vector_error": kb.vector_error}


# --------------------------------------------------------------------------- #
# 3. Write
# --------------------------------------------------------------------------- #
WRITE_SYSTEM = {
    "citizen": """You help a victim of cybercrime in India. Write what they should do now, in simple, calm English.
Use ONLY the numbered passages given. Every sentence MUST cite the id(s) of the passage(s) it uses.
- Start with the most urgent step. 4 to 8 short sentences.
- Do not add any action, phone number, website, amount or deadline that is not in the passages.
- If the victim already did something, do not tell them to do it again.
- A STEP passage is an action; a DOC passage is official background (use it to explain why).
Answer in JSON: {"sentences": [{"text": "...", "cites": ["id", ...]}, ...]}""",
    "cyber_cell": """You write a short brief for a police cyber-cell officer in India about a new complaint.
Use ONLY the numbered passages given. Every sentence MUST cite the id(s) of the passage(s) it uses.
- First sentence: what happened and what crime type it is (cite the most relevant step).
- Then the investigation steps in order of urgency, 3 to 7 sentences in total.
- Do not add any action, section number, phone number or amount that is not in the passages.
Answer in JSON: {"sentences": [{"text": "...", "cites": ["id", ...]}, ...]}""",
}


def _answer_schema(ids: list[str]) -> type[BaseModel]:
    cite_t = Literal[tuple(ids)]  # the decoder can only produce these ids
    sentence = create_model("Sentence", text=(str, ...), cites=(list[cite_t], ...))
    return create_model("Answer", sentences=(list[sentence], ...))


def _passages_block(steps, docs) -> str:
    lines = []
    for p in steps:
        lines.append(f"[{p.id}] STEP ({p.authority}): {p.text}")
    for p in docs:
        lines.append(f"[{p.id}] DOC ({p.authority}, {p.title[:70]}, {p.cite}): "
                     f"{' '.join(p.text.split()[:110])}")
    return "\n".join(lines)


def write(text: str, u: dict, label: str, steps, docs, audience: str, *, llm=chat_json) -> list[dict]:
    ids = [p.id for p in steps] + [p.id for p in docs]
    if not ids:
        return []
    facts = {k: u.get(k) for k in ("summary", "money_lost", "when", "how_contacted", "platforms",
                                   "already_done", "tactics")}
    user = (f"Crime type: {label} - {taxonomy.LABELS.get(label, '')}\n"
            f"What we understood: {json.dumps(facts, ensure_ascii=False)}\n\n"
            f"Complaint:\n<<<\n{' '.join(text.split()[:200])}\n>>>\n\n"
            f"PASSAGES:\n{_passages_block(steps, docs)}")
    ans = llm(WRITE_SYSTEM[audience], user, _answer_schema(ids), max_tokens=700)
    return [{"text": s.text.strip(), "cites": list(dict.fromkeys(s.cites))} for s in ans.sentences]


# --------------------------------------------------------------------------- #
# 4. Guard
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def safety_rules() -> list[dict]:
    path = Path(config.SAFETY_RULES_FILE)
    return json.loads(path.read_text(encoding="utf-8"))["rules"] if path.exists() else []


def _numbers(s: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*", s)}


def _rule_applies(rule: dict, label: str, audience: str, u: dict) -> bool:
    if rule["audience"] != audience:
        return False
    if not any(pb_mod.pattern_matches(p, label) for p in rule["labels"]):
        return False
    return "money_lost" not in rule or u.get("money_lost") == rule["money_lost"]


def guard(sentences: list[dict], *, text: str, u: dict, label: str, audience: str,
          steps, docs, kb=None) -> dict:
    kb = kb or kb_mod.default()
    by_id = {p.id: p for p in list(steps) + list(docs)}
    log: list[str] = []
    # a number is allowed if the complaint or any retrieved official passage contains it
    allowed_numbers = _numbers(text).union(*(_numbers(p.text) for p in by_id.values()))
    rules = [r for r in safety_rules() if _rule_applies(r, label, audience, u)]
    forbidden = {i for r in rules for i in r.get("forbid", [])}

    kept, seen = [], set()
    for s in sentences:
        key = re.sub(r"\W+", " ", s["text"].lower()).strip()
        if key in seen:
            log.append(f"dropped (repeated sentence): {s['text'][:60]}")
            continue
        seen.add(key)
        cites = [c for c in s["cites"] if c in by_id and c not in forbidden]
        if not cites:
            log.append(f"dropped (no valid citation): {s['text'][:60]}")
            continue
        bad = _numbers(s["text"]) - allowed_numbers
        if bad:
            log.append(f"dropped (number not in complaint or source: {sorted(bad)}): {s['text'][:60]}")
            continue
        kept.append({"text": s["text"], "cites": cites})

    source = "llm"
    if len(kept) < 2:
        log.append("fallback: fewer than 2 grounded sentences, showing the retrieved steps word for word")
        kept = [{"text": p.text, "cites": [p.id]} for p in steps if p.id not in forbidden]
        source = "fallback_verbatim"

    added = []
    cited = {c for s in kept for c in s["cites"]}
    for r in rules:
        for sid in r.get("require", []):
            if sid in cited:
                continue
            p = by_id.get(sid) or kb.by_id.get(sid)
            if p is None:
                continue
            kept.insert(0, {"text": p.text, "cites": [sid], "safety": r["id"]})
            by_id[sid] = p
            cited.add(sid)
            added.append(sid)
            log.append(f"safety {r['id']}: added required step {sid} word for word")
    return {"sentences": kept, "source": source, "guard_log": log, "safety_added": added,
            "passages": {i: _cite_dict(p) for i, p in by_id.items() if i in cited}}


def _cite_dict(p) -> dict:
    return {"id": p.id, "kind": p.kind, "authority": p.authority, "title": p.title,
            "cite": p.cite, "url": p.url, "text": p.text}


def step_dicts(steps) -> list[dict]:
    """Retrieved steps in the shape the UI's step list expects (SelectedStep fields)."""
    out = [{"id": p.id, "audience": p.audience, "phase": p.phase or "follow_up", "priority": i + 1,
            "text": p.text, "conditional": False, "condition": None, "authority": p.authority,
            "source_title": p.title, "cite": p.cite, "url": p.url,
            "rerank_score": round(p.score, 3) if p.score is not None else None}
           for i, p in enumerate(steps)]
    out.sort(key=lambda s: (PHASE_ORDER.get(s["phase"], 3), s["priority"]))
    return out


# --------------------------------------------------------------------------- #
# Public
# --------------------------------------------------------------------------- #
def triage(text: str, label: str, *, alt_labels: list[str] | None = None, llm=chat_json,
           kb=None) -> dict:
    kb = kb or kb_mod.default()
    labels = [label] + [l for l in (alt_labels or []) if l != label]
    u = understand(text, label, llm=llm)
    out = {"understanding": u, "labels_searched": labels}
    for aud in ("citizen", "cyber_cell"):
        r = retrieve(u, labels, aud, kb=kb)
        try:
            sentences = write(text, u, label, r["steps"], r["docs"], aud, llm=llm)
            err = None
        except LLMError as e:
            sentences, err = [], str(e)
        g = guard(sentences, text=text, u=u, label=label, audience=aud, steps=r["steps"],
                  docs=r["docs"], kb=kb)
        if err:
            g["guard_log"].insert(0, f"LLM failed: {err}")
        # the required safety steps also appear in the step list
        extra = [kb.by_id[i] for i in g["safety_added"] if i in kb.by_id
                 and i not in {p.id for p in r["steps"]}]
        out[aud] = {**g, "query": r["query"], "reranked": r["reranked"],
                    "steps": step_dicts(list(r["steps"]) + extra),
                    "docs": [_cite_dict(p) for p in r["docs"]]}
    return out
