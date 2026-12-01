"""Instrumented rebuilds of the triage graph, one per ablation arm.

Nothing here modifies app/services/agentic_rag_service.py. The production node
functions are imported and reused as-is; this module only rewires the edges,
substitutes a node when an arm requires it, and wraps every node in a timer and
an LLM-call counter. That matters for the paper's internal validity: the
"full" arm measured here executes exactly the code path the deployed API runs.

ARMS
    full        the deployed graph (A-B-C-D-E-F-G)
    no_sanitize A replaced by naive concatenation      -> value of OCR sanitation
    no_grade    D removed                              -> value of the doc grader
    no_critic   F removed                              -> value of the hallucination critic
    no_playbook G replaced by LLM-generated steps      -> value of sourced remediation
    linear      retrieve -> stuff -> generate, one LLM call, no guardrails
                -> the pre-agentic baseline

SELF-RETRIEVAL EXCLUSION
Held-out complaints are still in the index (see eval/dataset.py). The
instrumented retriever over-fetches and drops any document whose
`complaint_id` equals the query's own, so a case can never retrieve itself.
Without this the retrieval numbers are meaningless and the classification
numbers are inflated by a verbatim copy of the answer sitting in the context.
"""

from __future__ import annotations

import time
from typing import Callable, List, TypedDict

from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, START, END
from pydantic import BaseModel, Field

from app.services import agentic_rag_service as ars
from app.services.chroma_service import vector_db

TOP_K = 4
# Over-fetch so that dropping the self-match still leaves TOP_K documents.
_OVERFETCH = 3

ARMS = ("full", "no_sanitize", "no_grade", "no_critic", "no_playbook", "linear")


class EvalState(TypedDict, total=False):
    """Production `TriageState` plus the keys the harness needs to score a run.

    LangGraph derives its channels from this schema — a bare `dict` schema
    silently drops every node update, so the extra keys must be declared here
    rather than just written by the nodes.
    """

    # --- mirrors app.services.agentic_rag_service.TriageState ---
    raw_query: str
    raw_ocr_text: str
    cleaned_context: str
    retrieved_docs: List[str]
    generation_output: dict
    revision_count: int
    route: str
    critic_feedback: str
    incident_tags: List[str]
    # --- harness-only ---
    gold_complaint_id: str      # excluded from its own retrieval
    pre_grade_docs: List[str]   # what Node C returned, before Node D filtered
    pre_grade_meta: List[dict]  # corpus labels of those documents
    node_timings: dict          # node name -> cumulative seconds
    llm_calls: int              # model invocations this request issued


# ---------------------------------------------------------------------------
# Instrumentation wrappers
# ---------------------------------------------------------------------------
def _timed(name: str, fn: Callable, llm_calls: int = 0) -> Callable:
    """Wrap a node so it records wall time and how many LLM calls it made.

    `llm_calls` is the count this node issues when it runs. Nodes that skip
    their model call on a cheap path (Node A with no OCR text, Node D with no
    documents) correct the count themselves via `_llm_cost`.
    """

    def wrapped(state: dict) -> dict:
        started = time.perf_counter()
        update = fn(state) or {}
        elapsed = time.perf_counter() - started

        timings = dict(state.get("node_timings") or {})
        timings[name] = timings.get(name, 0.0) + elapsed

        cost = llm_calls if not hasattr(fn, "_llm_cost") else fn._llm_cost(state)
        update["node_timings"] = timings
        update["llm_calls"] = state.get("llm_calls", 0) + cost
        return update

    return wrapped


def _sanitize_cost(state: dict) -> int:
    """Node A short-circuits when there is no OCR text to clean."""
    return 1 if (state.get("raw_ocr_text") or "").strip() else 0


def _grade_cost(state: dict) -> int:
    """Node D short-circuits when retrieval returned nothing."""
    return 1 if (state.get("retrieved_docs") or []) else 0


ars.sanitize_context._llm_cost = _sanitize_cost
ars.grade_documents._llm_cost = _grade_cost


# ---------------------------------------------------------------------------
# Substitute nodes
# ---------------------------------------------------------------------------
def naive_fuse(state: dict) -> dict:
    """Node A ablated: concatenate the inputs, keeping every bit of UI noise."""
    raw_query = (state.get("raw_query") or "").strip()
    raw_ocr = (state.get("raw_ocr_text") or "").strip()
    return {"cleaned_context": f"{raw_query}\n{raw_ocr}".strip()}


naive_fuse._llm_cost = lambda state: 0


def instrumented_retrieve(state: dict) -> dict:
    """Node C, but keeping document metadata and excluding the query's own row.

    Writes both `pre_grade_docs` (what retrieval returned) and `retrieved_docs`
    (what Node D will filter). Retrieval metrics score `pre_grade_docs`;
    context-precision scores the difference between the two.
    """
    context = state.get("cleaned_context") or ""
    own_id = state.get("gold_complaint_id")

    try:
        results = vector_db.similarity_search(context, k=TOP_K + _OVERFETCH)
    except Exception as exc:
        print(f"[eval] retrieval failed: {exc!r}")
        return {"retrieved_docs": [], "pre_grade_docs": [], "pre_grade_meta": []}

    kept_text: List[str] = []
    kept_meta: List[dict] = []
    for doc in results:
        meta = doc.metadata or {}
        if own_id and meta.get("complaint_id") == own_id:
            continue  # never let a case retrieve itself
        kept_text.append(doc.page_content)
        kept_meta.append(
            {
                "complaint_id": meta.get("complaint_id"),
                "sub_category": meta.get("sub_category"),
                "primary_category": meta.get("primary_category"),
                "severity_level": meta.get("severity_level"),
            }
        )
        if len(kept_text) == TOP_K:
            break

    return {
        "retrieved_docs": kept_text,
        "pre_grade_docs": list(kept_text),
        "pre_grade_meta": kept_meta,
    }


instrumented_retrieve._llm_cost = lambda state: 0


# --- Node G ablated: let the model write the remediation steps itself --------
class _GeneratedSteps(BaseModel):
    """What the pipeline would return if remediation were generated, not sourced.

    Both fields are REQUIRED. With `default_factory=list` the model satisfies
    the schema by returning `{}`, and llama3.2 does exactly that every time —
    which would have made this arm look like "generated remediation produces
    nothing" instead of measuring what it is meant to measure. The comparison
    against Node G is only meaningful if the model actually writes its steps.
    """

    consumer_mitigation_steps: List[str] = Field(
        ..., description="Four to six concrete actions the victim must take now."
    )
    soc_investigation_playbook: List[str] = Field(
        ..., description="Four to six investigation actions for the Indian cyber cell."
    )


_generated_steps_prompt = ChatPromptTemplate.from_template(
    """You are an Indian cybercrime analyst. Given the incident and its
classification, write the remediation actions.

Produce two lists: actions for the victim, and investigation actions for the
Indian cyber cell. Be specific and actionable.

You MUST return at least four items in EACH list. Never return an empty list.

INCIDENT:
{cleaned_context}

CLASSIFICATION:
{classification}"""
)


def generated_playbook(state: dict) -> dict:
    """Node G ablated. Steps come from the model, so they carry no citation.

    Every step is stamped `origin: "analyst"` with no authority and no URL —
    which is precisely the measurement: citation coverage on this arm is zero
    by construction, against 100% on the arms that keep Node G.
    """
    output = dict(state.get("generation_output") or {})
    generator = ars.gen_llm.with_structured_output(_GeneratedSteps)

    try:
        result: _GeneratedSteps = generator.invoke(
            _generated_steps_prompt.format(
                cleaned_context=state.get("cleaned_context", ""),
                classification=output.get("threat_classification", ""),
            )
        )
        consumer, soc = result.consumer_mitigation_steps, result.soc_investigation_playbook
    except Exception as exc:
        print(f"[eval] generated-playbook arm failed: {exc!r}")
        consumer, soc = [], []

    output["consumer_mitigation_steps"] = [{"text": t, "origin": "analyst"} for t in consumer]
    output["soc_investigation_playbook"] = [{"text": t, "origin": "analyst"} for t in soc]
    return {"generation_output": output, "incident_tags": []}


generated_playbook._llm_cost = lambda state: 1


# --- The linear baseline: one retrieval, one generation, nothing else -------
class _LinearResult(BaseModel):
    threat_classification: str = Field(description="The specific fraud type.")
    legal_category: str = Field(description="The relevant legal or regulatory category.")
    confidence: str = Field(description="'high', 'medium' or 'low'.")
    reasoning: str = Field(description="Why this classification fits.")
    consumer_mitigation_steps: List[str] = Field(default_factory=list)
    soc_investigation_playbook: List[str] = Field(default_factory=list)


_linear_prompt = ChatPromptTemplate.from_template(
    """You are a cybercrime analyst. Using the retrieved historical complaints as
context, classify the incident and give remediation steps for the victim and
for the investigating cyber cell.

HISTORICAL CONTEXT:
{context}

INCIDENT:
{cleaned_context}"""
)


def linear_generate(state: dict) -> dict:
    """The pre-agentic baseline: stuff the retrieved docs in and generate once.

    No sanitation, no routing, no grading, no critic, no sourced playbook —
    the configuration this project's predecessor shipped. Deliberately given
    no jurisdiction instruction, because the guardrail is what the ablation is
    measuring; adding it here would test a different system.
    """
    docs = state.get("retrieved_docs") or []
    generator = ars.gen_llm.with_structured_output(_LinearResult)

    try:
        result: _LinearResult = generator.invoke(
            _linear_prompt.format(
                context="\n\n".join(docs) if docs else "No similar cases found.",
                cleaned_context=state.get("cleaned_context", ""),
            )
        )
        output = {
            "threat_classification": result.threat_classification.strip(),
            "legal_category": result.legal_category.strip(),
            "confidence": (result.confidence or "low").strip().lower(),
            "reasoning": result.reasoning.strip(),
            "consumer_mitigation_steps": [
                {"text": t, "origin": "analyst"} for t in result.consumer_mitigation_steps
            ],
            "soc_investigation_playbook": [
                {"text": t, "origin": "analyst"} for t in result.soc_investigation_playbook
            ],
        }
    except Exception as exc:
        print(f"[eval] linear baseline failed: {exc!r}")
        output = {
            "threat_classification": "Undetermined",
            "legal_category": "Undetermined",
            "confidence": "low",
            "reasoning": "Generation failed.",
            "consumer_mitigation_steps": [],
            "soc_investigation_playbook": [],
        }

    return {"generation_output": output}


linear_generate._llm_cost = lambda state: 1


# ---------------------------------------------------------------------------
# Graph assembly
# ---------------------------------------------------------------------------
def build_graph(arm: str):
    """Compile the graph for one ablation arm."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}; expected one of {ARMS}")

    workflow = StateGraph(EvalState)

    # ---- the linear baseline is its own two-node graph ----
    if arm == "linear":
        workflow.add_node("fuse", _timed("fuse", naive_fuse))
        workflow.add_node("retrieve", _timed("retrieve", instrumented_retrieve))
        workflow.add_node("generate_triage", _timed("generate_triage", linear_generate))
        workflow.add_edge(START, "fuse")
        workflow.add_edge("fuse", "retrieve")
        workflow.add_edge("retrieve", "generate_triage")
        workflow.add_edge("generate_triage", END)
        return workflow.compile()

    # ---- Node A ----
    node_a = naive_fuse if arm == "no_sanitize" else ars.sanitize_context
    workflow.add_node("sanitize_context", _timed("sanitize_context", node_a))

    # ---- Nodes B, C, E ----
    workflow.add_node("route_query", _timed("route_query", ars.route_query, llm_calls=1))
    workflow.add_node("retrieve", _timed("retrieve", instrumented_retrieve))
    workflow.add_node("generate_triage", _timed("generate_triage", ars.generate_triage, llm_calls=1))
    workflow.add_node("greeting", _timed("greeting", ars.greeting))

    # ---- Node G (or its ablation) ----
    node_g = generated_playbook if arm == "no_playbook" else ars.ground_playbook
    workflow.add_node("ground_playbook", _timed("ground_playbook", node_g))

    workflow.add_edge(START, "sanitize_context")
    workflow.add_edge("sanitize_context", "route_query")
    workflow.add_conditional_edges(
        "route_query",
        ars._route_after_router,
        {"greeting": "greeting", "retrieve": "retrieve"},
    )

    # ---- Node D, present unless ablated ----
    if arm == "no_grade":
        workflow.add_edge("retrieve", "generate_triage")
    else:
        workflow.add_node("grade_documents", _timed("grade_documents", ars.grade_documents))
        workflow.add_edge("retrieve", "grade_documents")
        workflow.add_edge("grade_documents", "generate_triage")

    # ---- Node F, present unless ablated ----
    if arm == "no_critic":
        workflow.add_edge("generate_triage", "ground_playbook")
    else:
        workflow.add_node("critique", _timed("critique", ars.critique, llm_calls=1))
        workflow.add_edge("generate_triage", "critique")
        workflow.add_conditional_edges(
            "critique",
            ars._route_after_critic,
            {"generate_triage": "generate_triage", "ground_playbook": "ground_playbook"},
        )

    workflow.add_edge("ground_playbook", END)
    workflow.add_edge("greeting", END)
    return workflow.compile()


_GRAPH_CACHE: dict[str, object] = {}


def get_graph(arm: str):
    """Compile each arm once and reuse it across the whole run."""
    if arm not in _GRAPH_CACHE:
        _GRAPH_CACHE[arm] = build_graph(arm)
    return _GRAPH_CACHE[arm]


def run_case(arm: str, case: dict) -> dict:
    """Execute one bench case through one arm and return the final graph state."""
    graph = get_graph(arm)
    started = time.perf_counter()
    state = graph.invoke(
        {
            "raw_query": case.get("raw_query") or "",
            "raw_ocr_text": case.get("raw_ocr_text") or "",
            "gold_complaint_id": case.get("gold_complaint_id"),
            "cleaned_context": "",
            "retrieved_docs": [],
            "pre_grade_docs": [],
            "pre_grade_meta": [],
            "generation_output": {},
            "revision_count": 0,
            "route": "",
            "critic_feedback": "",
            "incident_tags": [],
            "node_timings": {},
            "llm_calls": 0,
        }
    )
    state["total_latency_s"] = time.perf_counter() - started
    return state
