"""Phase 2 LangGraph pipeline: one message in, one triage result out.

 sanitize ─► route ─┬─ small_talk ─► canned reply ─────────────────────────────────► END
                    ├─ help_question ─► help  (RAG over playbook steps, cited) ──────► END
                    ├─ scam_check ─► scam (warning signs + RAG over scam patterns) ─► END
                    │                 └ follow-up questions; if the user engaged, the API
                    │                   drafts a complaint they confirm (see /scam/convert)
                    └─ complaint ─► classify ─► triage ─► similar ─► summarise ─► END
                         (TRIAGE_MODE=rules: classify ─► extract ─► playbook ─► similar ─► summarise)

 node       what                                                          LLM?
 sanitize   trim, cut to MAX_COMPLAINT_WORDS, regex identifiers            no
 route      C5: rules first, then a constrained 4-intent call              sometimes
 help       RAG #1: BM25 over the playbook steps, returned verbatim        no
 scam       RAG #2: warning-sign rules + BM25 over known scam patterns;    no
            advice = cited playbook steps the pattern points at
 classify   fine-tuned HingRoBERTa + vote of the 10 most similar TRAIN      no
            complaints (hybrid retrieval), a=0.8 (app/services/fusion.py);
            test sub acc 51.6%. Fallback: TF-IDF + LogReg
 triage     RAG triage (app/services/triage.py): LLM understanding ->      yes
            hybrid + rerank over playbook steps + official docs -> LLM
            writes a cited answer -> guard + safety rules. Citizen + officer
 extract    C7: fact form (LLM + grounding) + regex identifiers            yes
 playbook   C8: plan(label, facts) -> cited steps. A LOOKUP, not RAG       no
 similar    officer only: the classifier's neighbours = similar TRAIN cases  no
 summarise  C9: rule-based priority 1-5 + headline + LLM officer note     yes

RAG #3 (linked cases) runs in the API after a case is saved: retrieval over the
LIVE case store (shared identifiers + similar text), see app/services/cases.py.

Every node writes its time to state["timings"] and never raises: a failing
component is logged in state["errors"] and the graph continues with a fallback.
"""

from __future__ import annotations

import re
import time
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from app import config, taxonomy
from app.services import help as help_mod
from app.services import playbooks
from app.services import router as router_mod
from app.services import scam as scam_mod
from app.services import summary as summary_mod
from app.services.classify import prepare_text
from app.services.extract import extract_facts
from app.services.identifiers import extract_identifiers
from app.services.llm import chat_json
from app.services.retrieve import knn_vote, short

SMALL_TALK_REPLY = (
    "Hello! I help victims of cybercrime in India. Describe what happened (how you were contacted, "
    "what you shared or paid, and when), or ask a question like 'how do I block my card?'. "
    "If you lost money just now, call 1930 immediately.")


class State(TypedDict, total=False):
    text: str
    clean_text: str
    identifiers: dict
    intent: str
    route: dict
    hits: list[dict]
    knn_label: str | None
    classification: dict
    facts: dict
    plan: dict
    summary: dict
    reply: str
    help: dict
    scam: dict
    triage: dict
    understanding: dict
    timings: dict[str, float]
    errors: list[str]
    forced_intent: str


def _timed(name: str, fn: Callable[[State], dict]) -> Callable[[State], dict]:
    """Wrap a node: record its time, turn an exception into an error entry."""
    def node(state: State) -> dict:
        t0 = time.perf_counter()
        try:
            out = fn(state) or {}
        except Exception as e:  # noqa: BLE001 - the graph must never crash
            out = {"errors": state.get("errors", []) + [f"{name}: {type(e).__name__}: {e}"]}
        out["timings"] = {**state.get("timings", {}), name: round((time.perf_counter() - t0) * 1000)}
        return out
    return node


class Pipeline:
    """Holds the components; tests inject fakes (llm, retriever, label_model)."""

    def __init__(self, *, llm=chat_json, retriever=None, label_model=None,
                 similar_cases: str | None = None, officer_note: bool = True,
                 triage_mode: str | None = None, kb=None):
        self.llm = llm
        self.officer_note = officer_note
        self.similar_mode = similar_cases or config.SIMILAR_CASES  # off | low_confidence | always
        self.triage_mode = triage_mode or config.TRIAGE_MODE      # rag | rules
        self._retriever = retriever
        self._kb = kb
        if label_model is None:
            from app.services.fusion import load_default
            label_model = load_default()
        self.label_model = label_model  # .ranked(text, k); FusionClassifier also has .classify
        self.graph = build_graph(self)

    @property
    def retriever(self):
        if self._retriever is None:
            from app.services import retrieve
            self._retriever = retrieve.default()
        return self._retriever

    # ---------------- nodes ----------------
    def sanitize(self, s: State) -> dict:
        raw = s.get("text") or ""
        clean = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", raw)
        clean = re.sub(r"[ \t]+", " ", clean).strip()
        return {"clean_text": prepare_text(clean),
                "identifiers": extract_identifiers(clean).model_dump(),
                "errors": s.get("errors", [])}

    def route(self, s: State) -> dict:
        if s.get("forced_intent") in router_mod.INTENTS:
            return {"intent": s["forced_intent"],
                    "route": {"intent": s["forced_intent"], "source": "user",
                              "reason": "confirmed by the user"}}
        r = router_mod.route(s["clean_text"], llm=self.llm)
        return {"intent": r.intent, "route": {"intent": r.intent, "source": r.source,
                                               "reason": r.reason}}

    def small_talk(self, s: State) -> dict:
        return {"reply": SMALL_TALK_REPLY}

    def help(self, s: State) -> dict:
        return {"help": help_mod.answer(s["clean_text"])}

    def scam(self, s: State) -> dict:
        return {"scam": scam_mod.check(s["clean_text"])}

    def classify(self, s: State) -> dict:
        extra, hits = {}, None
        if hasattr(self.label_model, "classify"):  # fine-tuned model + retrieval vote
            r = self.label_model.classify(s["clean_text"], 3)
            ranked, hits = r["ranked"], r["hits"]
            extra = {"source": r["source"], "model_top": r["model_top"], "vote_top": r["vote_top"],
                     "alpha": r["alpha"], "k": r["k"]}
        else:
            ranked = self.label_model.ranked(s["clean_text"], 3)
            extra = {"source": "tfidf_logreg"}
        label, conf = ranked[0]
        out = {"classification": {
            "label": label, "confidence": round(conf, 3),
            "low_confidence": conf < config.LOW_CONFIDENCE,
            "top3": [{"label": l, "prob": round(p, 3)} for l, p in ranked],
            "label_description": taxonomy.LABELS[label], **extra}}
        if hits is not None:
            out["hits"] = [{**h.to_dict(), "snippet": short(h.text)} for h in hits]
            out["knn_label"] = knn_vote(hits)
        return out

    def triage(self, s: State) -> dict:
        from app.services import triage as triage_mod
        c = s["classification"]
        alt = [t["label"] for t in c["top3"][1:2]] if c.get("low_confidence") else []
        t = triage_mod.triage(s["clean_text"], c["label"], alt_labels=alt, llm=self.llm, kb=self._kb)
        return {"triage": t, "understanding": t["understanding"],
                "plan": {aud: t[aud]["steps"] for aud in ("citizen", "cyber_cell")}}

    def similar(self, s: State) -> dict:
        """Officer-only context; the label is already fixed."""
        if s.get("hits") is not None and "knn_label" in s:  # neighbours came with the label
            return {}
        c = s.get("classification") or {}
        if self.similar_mode == "off" or (self.similar_mode == "low_confidence"
                                          and not c.get("low_confidence")):
            return {"hits": [], "knn_label": None}
        hits = self.retriever.search(s["clean_text"])
        return {"hits": [{**h.to_dict(), "snippet": short(h.text)} for h in hits],
                "knn_label": knn_vote(hits)}

    def extract(self, s: State) -> dict:
        form = extract_facts(s["clean_text"], llm=self.llm)
        return {"facts": form.model_dump()}

    def playbook(self, s: State) -> dict:
        from app.schemas.facts import FactForm
        label = s["classification"]["label"]
        form = FactForm.model_validate(s["facts"]) if s.get("facts") else None
        steps = playbooks.plan(label, form.text if form else None)
        return {"plan": {aud: [x.model_dump() for x in lst] for aud, lst in steps.items()}}

    def summarise(self, s: State) -> dict:
        from app.schemas.facts import FactForm
        label = s["classification"]["label"]
        if s.get("triage"):
            u = s["triage"]["understanding"]
            out = summary_mod.summarise_understanding(label, u, s.get("identifiers"))
            out["officer_note"] = {"summary": u.get("summary") or out["headline"],
                                   "missing_info": [], "source": u.get("source", "llm")}
            out["similar_case_labels"] = [h["label"] for h in s.get("hits") or []]
            out["knn_label"] = s.get("knn_label")
            return {"summary": out}
        form = FactForm.model_validate(s["facts"]) if s.get("facts") else None
        out = summary_mod.summarise(label, form)
        if self.officer_note:
            out["officer_note"] = summary_mod.officer_note(s["clean_text"], label, form,
                                                           llm=self.llm)
        out["similar_case_labels"] = [h["label"] for h in s.get("hits") or []]
        out["knn_label"] = s.get("knn_label")
        return {"summary": out}


def _after_route(s: State) -> str:
    return {"small_talk": "small_talk", "help_question": "help",
            "scam_check": "scam"}.get(s.get("intent"), "classify")


def build_graph(p: Pipeline):
    g = StateGraph(State)
    branch = ("triage",) if p.triage_mode == "rag" else ("extract", "playbook")
    for name in ("sanitize", "route", "small_talk", "help", "scam", "classify",
                 *branch, "similar", "summarise"):
        g.add_node(name, _timed(name, getattr(p, name)))
    g.add_edge(START, "sanitize")
    g.add_edge("sanitize", "route")
    g.add_conditional_edges("route", _after_route,
                            {"small_talk": "small_talk", "help": "help", "scam": "scam",
                             "classify": "classify"})
    for end in ("small_talk", "help", "scam"):
        g.add_edge(end, END)
    if p.triage_mode == "rag":
        g.add_edge("classify", "triage")
        g.add_edge("triage", "similar")
    else:
        g.add_edge("classify", "extract")
        g.add_edge("extract", "playbook")
        g.add_edge("playbook", "similar")
    g.add_edge("similar", "summarise")
    g.add_edge("summarise", END)
    return g.compile()


_default: Pipeline | None = None


def run(text: str, intent: str | None = None) -> dict[str, Any]:
    """Run one message through the default pipeline; returns a JSON-serialisable dict.

    intent="complaint" skips the router (a draft the user confirmed after a scam check).
    """
    global _default
    if _default is None:
        _default = Pipeline()
    state = {"text": text, "timings": {}, "errors": []}
    if intent:
        state["forced_intent"] = intent
    out = _default.graph.invoke(state)
    out["timings"]["total"] = sum(out["timings"].values())
    out["model"] = config.OLLAMA_MODEL
    return dict(out)
