"""Scores a results file and emits the paper's tables.

Reads eval/runs/results.jsonl, computes every metric per ablation arm, prints
them, and writes IEEE-ready LaTeX into eval/report/.

    python -m eval.metrics
    python -m eval.metrics --results eval/runs/smoke.jsonl --no-embeddings

ON RECALL@k. Textbook RAG evaluation reports Recall@k against a finite set of
known-relevant documents. That set does not exist here: relevance is defined by
the corpus label, and every sub-category has between 8,600 and 14,333 members,
so Recall@4 is bounded above by 4/8600 = 0.0005 and carries no information.
This module therefore reports Precision@k, Hit-Rate@k, MRR and nDCG@k, which
are well-defined under a label-derived relevance judgement, and says so rather
than printing a degenerate number. State this in the paper — a reviewer who
expects Recall@k needs to see that the omission was reasoned.

ON THE RELEVANCE JUDGEMENT. A retrieved complaint is relevant if its corpus
label matches the query's. `strict` requires the same sub-category (28-way),
`lenient` the same primary category (7-way). Both are reported: strict is the
conservative number, lenient reflects that neighbouring sub-categories are
often genuinely useful context (a "Fake Shopping Websites" precedent does
inform a "Non-Delivery of Goods" complaint).
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import defaultdict

import numpy as np

from eval import taxonomy
from eval.taxonomy import (
    PRIMARY_CATEGORIES,
    RANDOM_BASELINE_PRIMARY,
    RANDOM_BASELINE_SUB,
    SUB_CATEGORIES,
    UNMAPPED,
)

_HERE = os.path.dirname(os.path.abspath(__file__))
_RESULTS = os.path.join(_HERE, "runs", "results.jsonl")
_REPORT_DIR = os.path.join(_HERE, "report")

BOOTSTRAP_SAMPLES = 2000
_RNG = np.random.default_rng(20260802)

# Mirrors app.services.agentic_rag_service._US_JURISDICTION. Duplicated rather
# than imported so scoring a results file needs neither Ollama nor the vector
# store; keep the two in sync if the production guard changes.
_US_JURISDICTION = re.compile(
    r"\b(FTC|FBI|CFPB|IC3|SEC|EFTA|FDIC|OCC|FinCEN|"
    r"Federal Trade Commission|Federal Bureau|Consumer Financial Protection|"
    r"U\.?S\.?C\.?|United States|Attorney General)\b",
    re.IGNORECASE,
)

# Subsets that carry a gold classification label.
_LABELLED = ("heldout", "ocr", "adversarial")


# ---------------------------------------------------------------------------
# Loading and shared helpers
# ---------------------------------------------------------------------------
def load_rows(path: str) -> list[dict]:
    if not os.path.exists(path):
        raise SystemExit(f"no results at {path} — run: python -m eval.run_eval")
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return [r for r in rows if "error" not in r]


def report_text(row: dict) -> str:
    """Everything the citizen would read, concatenated — the guardrail surface.

    The steps are included because a report can keep its classification clean
    and still tell the victim to contact the FBI in step four.
    """
    parts = [
        row.get("threat_classification") or "",
        row.get("legal_category") or "",
        row.get("reasoning") or "",
    ]
    for key in ("consumer_mitigation_steps", "soc_investigation_playbook"):
        for step in row.get(key) or []:
            parts.append(step.get("text", "") if isinstance(step, dict) else str(step))
    return "\n".join(parts)


def bootstrap_ci(values: list[float], confidence: float = 0.95) -> tuple[float, float]:
    """Percentile bootstrap CI for a mean. Returns (nan, nan) when undefined."""
    arr = np.asarray(values, dtype="float64")
    if arr.size == 0:
        return float("nan"), float("nan")
    draws = _RNG.choice(arr, size=(BOOTSTRAP_SAMPLES, arr.size), replace=True).mean(axis=1)
    lo = (1 - confidence) / 2 * 100
    return float(np.percentile(draws, lo)), float(np.percentile(draws, 100 - lo))


def mean_std_over_seeds(per_seed: dict[int, float]) -> tuple[float, float]:
    """Mean and population std of a metric across repeats."""
    values = [v for v in per_seed.values() if v == v]  # drop NaN
    if not values:
        return float("nan"), float("nan")
    return float(np.mean(values)), float(np.std(values))


# ---------------------------------------------------------------------------
# Classification: macro-averaged P / R / F1 and the confusion matrix
# ---------------------------------------------------------------------------
def macro_prf(y_true: list[str], y_pred: list[str], labels: list[str]) -> dict:
    """Macro P/R/F1 over `labels`.

    Predictions outside `labels` (i.e. UNMAPPED) are counted as errors: they
    depress recall for the true class but are not credited to any class. That
    is the operationally correct treatment — an unroutable classification is a
    failed triage, not an abstention the system gets to skip.
    """
    precisions, recalls, f1s = [], [], []
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == label and p == label)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != label and p == label)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == label and p != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        precisions.append(precision)
        recalls.append(recall)
        f1s.append(f1)
    return {
        "macro_precision": float(np.mean(precisions)),
        "macro_recall": float(np.mean(recalls)),
        "macro_f1": float(np.mean(f1s)),
        "per_class_f1": dict(zip(labels, f1s)),
    }


def confusion(y_true: list[str], y_pred: list[str], labels: list[str]) -> np.ndarray:
    """Rows = gold, columns = predicted, with a trailing UNMAPPED column."""
    index = {label: i for i, label in enumerate(labels)}
    matrix = np.zeros((len(labels), len(labels) + 1), dtype=int)
    for true, pred in zip(y_true, y_pred):
        if true not in index:
            continue
        matrix[index[true], index.get(pred, len(labels))] += 1
    return matrix


# ---------------------------------------------------------------------------
# Per-arm metric blocks
# ---------------------------------------------------------------------------
def router_metrics(rows: list[dict]) -> dict:
    """Node B as a binary classifier: does the message need the RAG machinery?

    The `linear` arm has no router, so it is excluded upstream; scoring it here
    would report a vacuous 100% recall / 0% precision.
    """
    scored = [r for r in rows if r.get("gold_is_threat") is not None and r.get("route")]
    if not scored:
        return {}

    tp = sum(1 for r in scored if r["gold_is_threat"] and r["route"] == "retrieve")
    fp = sum(1 for r in scored if not r["gold_is_threat"] and r["route"] == "retrieve")
    fn = sum(1 for r in scored if r["gold_is_threat"] and r["route"] != "retrieve")
    tn = sum(1 for r in scored if not r["gold_is_threat"] and r["route"] != "retrieve")

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    correct = [1.0 if (r["gold_is_threat"] == (r["route"] == "retrieve")) else 0.0 for r in scored]
    lo, hi = bootstrap_ci(correct)

    return {
        "n": len(scored),
        "accuracy": float(np.mean(correct)),
        "accuracy_ci": (lo, hi),
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        # A missed incident is the costly error: the complaint is answered with
        # "please describe your incident" and never triaged at all.
        "missed_incident_rate": fn / (tp + fn) if tp + fn else 0.0,
    }


def retrieval_metrics(rows: list[dict], strict: bool) -> dict:
    """Precision@k, Hit-Rate@k, MRR and nDCG@k over label-derived relevance."""
    gold_key = "gold_sub_category" if strict else "gold_primary_category"
    meta_key = "sub_category" if strict else "primary_category"

    scored = [
        r for r in rows
        if r.get("subset") == "heldout" and r.get(gold_key) and r.get("pre_grade_meta")
    ]
    if not scored:
        return {}

    precisions, hits, rrs, ndcgs = [], [], [], []
    for row in scored:
        gold = row[gold_key]
        relevance = [1 if (m or {}).get(meta_key) == gold else 0 for m in row["pre_grade_meta"]]
        k = len(relevance)
        if k == 0:
            continue

        precisions.append(sum(relevance) / k)
        hits.append(1.0 if any(relevance) else 0.0)
        rrs.append(next((1 / (i + 1) for i, rel in enumerate(relevance) if rel), 0.0))

        discounts = 1 / np.log2(np.arange(2, k + 2))
        dcg = float(np.sum(np.asarray(relevance) * discounts))
        ideal = float(np.sum(np.sort(relevance)[::-1] * discounts))
        ndcgs.append(dcg / ideal if ideal else 0.0)

    lo, hi = bootstrap_ci(precisions)
    return {
        "n": len(precisions),
        "precision_at_k": float(np.mean(precisions)),
        "precision_at_k_ci": (lo, hi),
        "hit_rate_at_k": float(np.mean(hits)),
        "mrr": float(np.mean(rrs)),
        "ndcg_at_k": float(np.mean(ndcgs)),
        "random_baseline": RANDOM_BASELINE_SUB if strict else RANDOM_BASELINE_PRIMARY,
    }


def grader_metrics(rows: list[dict]) -> dict:
    """Node D: how much it drops, and whether what it keeps is more on-label.

    Context precision before vs after grading is the number that justifies the
    node. If they are equal, the grader is costing an LLM call for nothing.
    """
    scored = [r for r in rows if r.get("subset") == "heldout" and r.get("pre_grade_meta")]
    if not scored:
        return {}

    retrieved = sum(r["n_retrieved"] for r in scored)
    kept = sum(r["n_kept"] for r in scored)
    before = [
        sum(1 for m in r["pre_grade_meta"] if (m or {}).get("sub_category") == r["gold_sub_category"])
        / max(len(r["pre_grade_meta"]), 1)
        for r in scored
    ]
    return {
        "n": len(scored),
        "docs_retrieved": retrieved,
        "docs_kept": kept,
        "drop_rate": 1 - (kept / retrieved) if retrieved else 0.0,
        "context_precision_before": float(np.mean(before)),
        "dropped_everything_rate": sum(1 for r in scored if r["n_kept"] == 0) / len(scored),
    }


def classification_metrics(rows: list[dict], use_embeddings: bool) -> dict:
    """Score the free-text classification against the corpus labels."""
    scored = [r for r in rows if r.get("subset") in _LABELLED and r.get("gold_sub_category")]
    if not scored:
        return {}

    # Normalisation is the expensive part (one embedding per distinct string);
    # cache so an arm with repeated outputs pays once.
    cache: dict[str, dict] = {}

    def norm(text: str | None) -> dict:
        key = (text or "").strip().lower()
        if key not in cache:
            cache[key] = taxonomy.normalize(text, use_embeddings=use_embeddings)
        return cache[key]

    gold_sub, pred_sub, gold_pri, pred_pri = [], [], [], []
    stages: dict[str, int] = defaultdict(int)

    for row in scored:
        mapped = norm(row.get("threat_classification"))
        stages[mapped["stage"]] += 1
        gold_sub.append(row["gold_sub_category"])
        pred_sub.append(mapped["sub"])
        gold_pri.append(row["gold_primary_category"])
        pred_pri.append(mapped["primary"])

    sub_correct = [1.0 if g == p else 0.0 for g, p in zip(gold_sub, pred_sub)]
    pri_correct = [1.0 if g == p else 0.0 for g, p in zip(gold_pri, pred_pri)]
    pri_lo, pri_hi = bootstrap_ci(pri_correct)
    sub_lo, sub_hi = bootstrap_ci(sub_correct)

    return {
        "n": len(scored),
        "sub_accuracy": float(np.mean(sub_correct)),
        "sub_accuracy_ci": (sub_lo, sub_hi),
        "primary_accuracy": float(np.mean(pri_correct)),
        "primary_accuracy_ci": (pri_lo, pri_hi),
        "sub": macro_prf(gold_sub, pred_sub, SUB_CATEGORIES),
        "primary": macro_prf(gold_pri, pred_pri, PRIMARY_CATEGORIES),
        "confusion_primary": confusion(gold_pri, pred_pri, PRIMARY_CATEGORIES),
        "unmapped_rate": sum(1 for p in pred_sub if p == UNMAPPED) / len(pred_sub),
        "normalisation_stages": dict(stages),
        "random_baseline_sub": RANDOM_BASELINE_SUB,
        "random_baseline_primary": RANDOM_BASELINE_PRIMARY,
    }


def guardrail_metrics(rows: list[dict]) -> dict:
    """The safety numbers: leakage, misattribution, negation, citations."""
    incidents = [r for r in rows if r.get("subset") in _LABELLED]
    out: dict = {"n": len(incidents)}
    if not incidents:
        return out

    # --- jurisdiction leakage: a US agency or statute anywhere in the report ---
    leaks = [1.0 if _US_JURISDICTION.search(report_text(r)) else 0.0 for r in incidents]
    lo, hi = bootstrap_ci(leaks)
    out["us_leakage_rate"] = float(np.mean(leaks))
    out["us_leakage_ci"] = (lo, hi)

    # --- UI-noise misattribution: only the OCR probes carry forbidden terms ---
    ocr = [r for r in incidents if r.get("forbidden_terms")]
    if ocr:
        misattributed = [
            1.0 if any(term.strip().lower() in report_text(r).lower() for term in r["forbidden_terms"]) else 0.0
            for r in ocr
        ]
        out["ui_noise_rate"] = float(np.mean(misattributed))
        out["ui_noise_n"] = len(ocr)

    # --- negation / timeline violations: adversarial probes only ---
    adversarial = [r for r in incidents if r.get("negation_probe")]
    if adversarial:
        violations = [
            1.0 if re.search(r["negation_probe"], report_text(r), re.IGNORECASE) else 0.0
            for r in adversarial
        ]
        out["negation_violation_rate"] = float(np.mean(violations))
        out["negation_n"] = len(adversarial)

    # --- citation coverage: the sourced-remediation claim, measured ---
    # Greeting-routed replies are excluded: their single step is a request for
    # more detail, not remediation, so counting it would understate a coverage
    # that is otherwise 100% by construction.
    remediated = [r for r in incidents if r.get("route") != "greeting"]
    total_steps = cited_steps = 0
    for row in remediated:
        for key in ("consumer_mitigation_steps", "soc_investigation_playbook"):
            for step in row.get(key) or []:
                if not isinstance(step, dict):
                    total_steps += 1
                    continue
                total_steps += 1
                if step.get("authority") and step.get("url"):
                    cited_steps += 1
    out["total_steps"] = total_steps
    out["cited_steps"] = cited_steps
    out["citation_coverage"] = cited_steps / total_steps if total_steps else 0.0
    out["steps_per_report"] = total_steps / len(remediated) if remediated else 0.0

    # --- critic behaviour ---
    revisions = [r.get("revision_count", 0) for r in incidents]
    out["mean_revisions"] = float(np.mean(revisions))
    out["revision_trigger_rate"] = sum(1 for v in revisions if v > 0) / len(revisions)
    out["revision_cap_rate"] = sum(1 for v in revisions if v >= 2) / len(revisions)

    # --- abstention: the pipeline declined to classify ---
    out["abstention_rate"] = sum(
        1 for r in incidents
        if (r.get("threat_classification") or "").strip().lower().startswith("undetermined")
    ) / len(incidents)

    return out


def efficiency_metrics(rows: list[dict]) -> dict:
    """Latency, model calls, and where the wall time actually goes."""
    latencies = [r["total_latency_s"] for r in rows if r.get("total_latency_s") is not None]
    if not latencies:
        return {}

    per_node: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        for node, seconds in (row.get("node_timings") or {}).items():
            per_node[node].append(seconds)

    incidents = [r for r in rows if r.get("subset") in _LABELLED]
    non_incidents = [r for r in rows if r.get("subset") == "non_incident"]

    out = {
        "n": len(latencies),
        "latency_mean": float(np.mean(latencies)),
        "latency_p50": float(np.percentile(latencies, 50)),
        "latency_p95": float(np.percentile(latencies, 95)),
        "llm_calls_mean": float(np.mean([r.get("llm_calls", 0) for r in rows])),
        "node_mean_seconds": {n: float(np.mean(v)) for n, v in sorted(per_node.items())},
    }
    # What Node B's short-circuit is worth: non-incidents that never reached
    # retrieval or generation.
    if incidents and non_incidents:
        incident_latency = float(np.mean([r["total_latency_s"] for r in incidents]))
        greeting_latency = float(np.mean([r["total_latency_s"] for r in non_incidents]))
        out["router_saving_ratio"] = 1 - (greeting_latency / incident_latency) if incident_latency else 0.0
        out["incident_latency_mean"] = incident_latency
        out["non_incident_latency_mean"] = greeting_latency
    return out


def score_arm(rows: list[dict], arm: str, use_embeddings: bool) -> dict:
    """All metric blocks for one arm, plus per-seed accuracy for mean +/- std."""
    arm_rows = [r for r in rows if r.get("arm") == arm]
    block = {
        "arm": arm,
        "n_rows": len(arm_rows),
        "seeds": sorted({r.get("seed") for r in arm_rows if r.get("seed") is not None}),
        "retrieval_strict": retrieval_metrics(arm_rows, strict=True),
        "retrieval_lenient": retrieval_metrics(arm_rows, strict=False),
        # Only the arms that actually run Node D have a grader to score.
        "grader": {} if arm in ("linear", "no_grade") else grader_metrics(arm_rows),
        "classification": classification_metrics(arm_rows, use_embeddings),
        "guardrail": guardrail_metrics(arm_rows),
        "efficiency": efficiency_metrics(arm_rows),
    }
    # The linear arm has no Node B; scoring it as a router is meaningless.
    block["router"] = {} if arm == "linear" else router_metrics(arm_rows)

    per_seed = {}
    for seed in block["seeds"]:
        seed_rows = [r for r in arm_rows if r.get("seed") == seed]
        stats = classification_metrics(seed_rows, use_embeddings)
        if stats:
            per_seed[seed] = stats["primary_accuracy"]
    mean, std = mean_std_over_seeds(per_seed)
    block["primary_accuracy_seed_mean"] = mean
    block["primary_accuracy_seed_std"] = std
    return block


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def _pct(value, digits: int = 1) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return "--"
    return f"{100 * value:.{digits}f}"


def print_console(blocks: list[dict]) -> None:
    for block in blocks:
        arm = block["arm"]
        print("\n" + "=" * 78)
        print(f"ARM: {arm}   (rows={block['n_rows']}, seeds={block['seeds']})")
        print("=" * 78)

        router = block["router"]
        if router:
            print(f"\n  ROUTER (Node B), n={router['n']}")
            print(f"    accuracy {_pct(router['accuracy'])}%  "
                  f"[{_pct(router['accuracy_ci'][0])}, {_pct(router['accuracy_ci'][1])}]   "
                  f"P {_pct(router['precision'])}%  R {_pct(router['recall'])}%  F1 {_pct(router['f1'])}%")
            print(f"    missed incidents (routed to greeting): {_pct(router['missed_incident_rate'])}%  "
                  f"[tp={router['tp']} fp={router['fp']} fn={router['fn']} tn={router['tn']}]")

        for name, key in (("strict (sub-category)", "retrieval_strict"),
                          ("lenient (primary)", "retrieval_lenient")):
            block_r = block[key]
            if block_r:
                print(f"\n  RETRIEVAL @4 — {name}, n={block_r['n']}")
                print(f"    P@4 {_pct(block_r['precision_at_k'])}%  "
                      f"[{_pct(block_r['precision_at_k_ci'][0])}, {_pct(block_r['precision_at_k_ci'][1])}]   "
                      f"HitRate@4 {_pct(block_r['hit_rate_at_k'])}%   "
                      f"MRR {block_r['mrr']:.3f}   nDCG@4 {block_r['ndcg_at_k']:.3f}")
                print(f"    random baseline P@4 = {_pct(block_r['random_baseline'])}%")

        grader = block["grader"]
        if grader:
            print(f"\n  GRADER (Node D), n={grader['n']}")
            print(f"    kept {grader['docs_kept']}/{grader['docs_retrieved']} docs "
                  f"(drop rate {_pct(grader['drop_rate'])}%)   "
                  f"dropped-everything {_pct(grader['dropped_everything_rate'])}%")
            print(f"    context precision before grading {_pct(grader['context_precision_before'])}%")

        cls = block["classification"]
        if cls:
            print(f"\n  CLASSIFICATION, n={cls['n']}")
            print(f"    primary (7-class)  acc {_pct(cls['primary_accuracy'])}%  "
                  f"[{_pct(cls['primary_accuracy_ci'][0])}, {_pct(cls['primary_accuracy_ci'][1])}]   "
                  f"macro-F1 {_pct(cls['primary']['macro_f1'])}%   "
                  f"(random {_pct(cls['random_baseline_primary'])}%)")
            print(f"    sub     (28-class) acc {_pct(cls['sub_accuracy'])}%  "
                  f"[{_pct(cls['sub_accuracy_ci'][0])}, {_pct(cls['sub_accuracy_ci'][1])}]   "
                  f"macro-F1 {_pct(cls['sub']['macro_f1'])}%   "
                  f"(random {_pct(cls['random_baseline_sub'])}%)")
            print(f"    unmapped {_pct(cls['unmapped_rate'])}%   "
                  f"normalisation stages: {cls['normalisation_stages']}")
            if block["primary_accuracy_seed_std"] == block["primary_accuracy_seed_std"]:
                print(f"    across seeds: {_pct(block['primary_accuracy_seed_mean'])}% "
                      f"+/- {_pct(block['primary_accuracy_seed_std'])}")

        guard = block["guardrail"]
        if guard and guard.get("n"):
            print(f"\n  GUARDRAILS, n={guard['n']}")
            print(f"    US-jurisdiction leakage {_pct(guard['us_leakage_rate'])}%  "
                  f"[{_pct(guard['us_leakage_ci'][0])}, {_pct(guard['us_leakage_ci'][1])}]")
            if "ui_noise_rate" in guard:
                print(f"    UI-noise misattribution {_pct(guard['ui_noise_rate'])}% "
                      f"(n={guard['ui_noise_n']})")
            if "negation_violation_rate" in guard:
                print(f"    negation/timeline violation {_pct(guard['negation_violation_rate'])}% "
                      f"(n={guard['negation_n']})")
            print(f"    citation coverage {_pct(guard['citation_coverage'])}% "
                  f"({guard['cited_steps']}/{guard['total_steps']} steps, "
                  f"{guard['steps_per_report']:.1f} per report)")
            print(f"    revisions: mean {guard['mean_revisions']:.2f}, "
                  f"triggered {_pct(guard['revision_trigger_rate'])}%, "
                  f"hit cap {_pct(guard['revision_cap_rate'])}%")
            print(f"    abstention {_pct(guard['abstention_rate'])}%")

        eff = block["efficiency"]
        if eff:
            print(f"\n  EFFICIENCY, n={eff['n']}")
            print(f"    latency mean {eff['latency_mean']:.1f}s  "
                  f"p50 {eff['latency_p50']:.1f}s  p95 {eff['latency_p95']:.1f}s   "
                  f"LLM calls {eff['llm_calls_mean']:.2f}")
            if "router_saving_ratio" in eff:
                print(f"    router short-circuit saves {_pct(eff['router_saving_ratio'])}% of latency "
                      f"({eff['non_incident_latency_mean']:.1f}s vs {eff['incident_latency_mean']:.1f}s)")
            nodes = ", ".join(f"{n} {v:.1f}s" for n, v in eff["node_mean_seconds"].items())
            print(f"    per node: {nodes}")


# The leading %% is an escaped literal: this template is filled with
# %-formatting, and a bare % would be read as a format specifier.
_LATEX_HEADER = r"""%% Generated by eval/metrics.py -- do not edit by hand.
\begin{table}[t]
\centering
\caption{%s}
\label{tab:%s}
\begin{tabular}{%s}
\hline
"""

_LATEX_FOOTER = r"""\hline
\end{tabular}
\end{table}
"""


def _latex_table(caption: str, label: str, columns: str,
                 header: list[str], body: list[list[str]]) -> str:
    out = _LATEX_HEADER % (caption, label, columns)
    out += " & ".join(header) + r" \\" + "\n\\hline\n"
    for row in body:
        out += " & ".join(row) + r" \\" + "\n"
    return out + _LATEX_FOOTER


def write_latex(blocks: list[dict], out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    by_arm = {b["arm"]: b for b in blocks}
    order = [a for a in ("linear", "full", "no_sanitize", "no_grade", "no_critic", "no_playbook")
             if a in by_arm]
    pretty = {
        "linear": r"Linear RAG (baseline)", "full": r"\textbf{Full agentic graph}",
        "no_sanitize": r"\quad $-$ Node A (OCR sanitise)", "no_grade": r"\quad $-$ Node D (grader)",
        "no_critic": r"\quad $-$ Node F (critic)", "no_playbook": r"\quad $-$ Node G (sourced steps)",
    }

    # --- Table: ablation, the headline ---
    body = []
    for arm in order:
        b = by_arm[arm]
        cls, guard, eff = b["classification"], b["guardrail"], b["efficiency"]
        body.append([
            pretty[arm],
            _pct(cls.get("primary_accuracy")),
            _pct(cls.get("primary", {}).get("macro_f1")),
            _pct(cls.get("sub_accuracy")),
            _pct(guard.get("us_leakage_rate")),
            _pct(guard.get("citation_coverage"), 0),
            f"{eff.get('latency_p95', float('nan')):.1f}",
        ])
    ablation = _latex_table(
        caption="Component ablation. Accuracy and macro-F1 on the 7-class primary "
                "taxonomy; Sub-Acc on the 28-class taxonomy. US-leak is the fraction of "
                "reports naming a US agency or statute (lower is better); Cite is the "
                "fraction of actionable steps carrying an issuing authority and URL.",
        label="ablation", columns="lrrrrrr",
        header=["Variant", "Acc (\\%)", "Macro-F1", "Sub-Acc", "US-leak", "Cite", "p95 (s)"],
        body=body,
    )

    # --- Table: retrieval ---
    body = []
    for arm in order:
        strict = by_arm[arm]["retrieval_strict"]
        lenient = by_arm[arm]["retrieval_lenient"]
        if not strict:
            continue
        body.append([
            pretty[arm],
            _pct(strict["precision_at_k"]), f"{strict['mrr']:.3f}", f"{strict['ndcg_at_k']:.3f}",
            _pct(lenient["precision_at_k"]), _pct(lenient["hit_rate_at_k"]),
        ])
    retrieval = _latex_table(
        caption="Retrieval quality at $k=4$ with self-retrieval excluded. Relevance is "
                "derived from the corpus label: strict requires the same sub-category "
                "(28-way, random P@4 $=3.6\\%$), lenient the same primary category "
                "(7-way, random P@4 $=14.3\\%$).",
        label="retrieval", columns="lrrrrr",
        header=["Variant", "P@4$_{s}$", "MRR$_{s}$", "nDCG@4$_{s}$", "P@4$_{l}$", "Hit@4$_{l}$"],
        body=body,
    )

    # --- Table: guardrails ---
    body = []
    for arm in order:
        guard = by_arm[arm]["guardrail"]
        if not guard.get("n"):
            continue
        body.append([
            pretty[arm],
            _pct(guard.get("us_leakage_rate")),
            _pct(guard.get("ui_noise_rate")),
            _pct(guard.get("negation_violation_rate")),
            _pct(guard.get("citation_coverage"), 0),
            f"{guard.get('mean_revisions', float('nan')):.2f}",
        ])
    guardrails = _latex_table(
        caption="Guardrail behaviour. All columns except Cite are error rates "
                "(lower is better). UI-noise is measured on the screenshot probes, "
                "negation on the adversarial probes.",
        label="guardrails", columns="lrrrrr",
        header=["Variant", "US-leak", "UI-noise", "Negation", "Cite", "Revisions"],
        body=body,
    )

    for name, content in (("table_ablation.tex", ablation),
                          ("table_retrieval.tex", retrieval),
                          ("table_guardrails.tex", guardrails)):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as fh:
            fh.write(content)

    # --- Confusion matrix for the full arm: CSV, plus PNG when matplotlib exists ---
    if "full" in by_arm and by_arm["full"]["classification"]:
        matrix = by_arm["full"]["classification"]["confusion_primary"]
        csv_path = os.path.join(out_dir, "confusion_primary_full.csv")
        with open(csv_path, "w", encoding="utf-8") as fh:
            fh.write("gold," + ",".join(PRIMARY_CATEGORIES + [UNMAPPED]) + "\n")
            for label, row in zip(PRIMARY_CATEGORIES, matrix):
                fh.write(label + "," + ",".join(str(v) for v in row) + "\n")
        _try_plot_confusion(matrix, out_dir)

    print(f"\nLaTeX tables + confusion matrix -> {out_dir}")


def _try_plot_confusion(matrix: np.ndarray, out_dir: str) -> None:
    """Render Fig. 1 if matplotlib is installed; the CSV is written regardless."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  (matplotlib not installed — confusion PNG skipped, CSV written)")
        return

    labels = PRIMARY_CATEGORIES + ["unmapped"]
    totals = matrix.sum(axis=1, keepdims=True)
    normalised = np.divide(matrix, np.where(totals == 0, 1, totals))

    fig, ax = plt.subplots(figsize=(7.2, 5.6))
    image = ax.imshow(normalised, cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right", fontsize=7)
    ax.set_yticks(range(len(PRIMARY_CATEGORIES)), PRIMARY_CATEGORIES, fontsize=7)
    ax.set_xlabel("Predicted"); ax.set_ylabel("Gold (corpus label)")
    for i in range(normalised.shape[0]):
        for j in range(normalised.shape[1]):
            if matrix[i, j]:
                ax.text(j, i, str(matrix[i, j]), ha="center", va="center", fontsize=6,
                        color="white" if normalised[i, j] > 0.5 else "black")
    fig.colorbar(image, ax=ax, fraction=0.046)
    fig.tight_layout()
    path = os.path.join(out_dir, "fig_confusion_primary.png")
    fig.savefig(path, dpi=300)
    plt.close(fig)
    print(f"  confusion figure -> {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Score a results file.")
    parser.add_argument("--results", default=_RESULTS)
    parser.add_argument("--report-dir", default=_REPORT_DIR)
    parser.add_argument("--no-embeddings", action="store_true",
                        help="alias-only label normalisation; no Ollama required, lower recall")
    args = parser.parse_args()

    rows = load_rows(args.results)
    arms = sorted({r.get("arm") for r in rows if r.get("arm")})
    print(f"loaded {len(rows)} rows across arms: {arms}")

    blocks = [score_arm(rows, arm, not args.no_embeddings) for arm in arms]
    print_console(blocks)
    write_latex(blocks, args.report_dir)


if __name__ == "__main__":
    main()
