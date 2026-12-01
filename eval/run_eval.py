"""Executes the bench: every (case x arm x seed) combination, appended to JSONL.

This module deliberately records raw pipeline output and derives nothing. All
scoring lives in eval/metrics.py, so metrics can be revised and recomputed
without paying for another inference run — a full sweep is measured in hours,
not minutes.

REPRODUCIBILITY. Ollama accepts a sampling `seed`; each repeat sets it on both
LLM handles, so a repeat is reproducible rather than merely re-rolled. The
generator runs at temperature 0.2, so repeats still differ; report mean and
standard deviation across them, never a single run.

RESUMABILITY. The output file is append-only and keyed by
(case_id, arm, seed). Re-running skips completed combinations, so a sweep can
be interrupted and continued. Pass --overwrite to start clean.

COST. One case through one arm takes roughly 12-16 s on the target hardware.
314 cases x 6 arms x 3 seeds is about 22 hours. The tiers below exist so a
paper deadline does not require the full sweep:

    # headline arms, full bench, 3 seeds   (~5 h)
    python -m eval.run_eval --arms full linear --seeds 1 2 3

    # ablations on a stratified quarter of the held-out set, 1 seed  (~2 h)
    python -m eval.run_eval --arms no_sanitize no_grade no_critic no_playbook \
        --seeds 1 --per-sub-limit 3

    # smoke test before committing to either  (~3 min)
    python -m eval.run_eval --arms full --seeds 1 --limit 8
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict

from app.services import agentic_rag_service as ars
from eval.variants import ARMS, run_case

_HERE = os.path.dirname(os.path.abspath(__file__))
_TESTSET = os.path.join(_HERE, "testset.jsonl")
_RUNS_DIR = os.path.join(_HERE, "runs")

# Gold fields copied into each result row so metrics.py never has to re-join
# against the test set.
_GOLD_FIELDS = (
    "subset",
    "gold_is_threat",
    "gold_complaint_id",
    "gold_sub_category",
    "gold_primary_category",
    "gold_severity",
    "gold_routing_department",
    "gold_platform",
    "forbidden_terms",
    "negation_probe",
)


def load_testset(path: str = _TESTSET) -> list[dict]:
    if not os.path.exists(path):
        raise SystemExit(f"no test set at {path} — run: python -m eval.dataset")
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def select_cases(cases: list[dict], subsets: list[str] | None,
                 per_sub_limit: int | None, limit: int | None) -> list[dict]:
    """Filter the bench down to the slice this run should cover.

    `per_sub_limit` subsamples the held-out set while preserving its
    stratification, so a cheap ablation run still covers all 28 sub-categories.
    The probe subsets are never subsampled — they are small and each probe
    tests a distinct guardrail.
    """
    if subsets:
        cases = [c for c in cases if c["subset"] in subsets]

    if per_sub_limit:
        seen: dict[str, int] = defaultdict(int)
        kept = []
        for case in cases:
            if case["subset"] != "heldout":
                kept.append(case)
                continue
            sub = case["gold_sub_category"]
            if seen[sub] < per_sub_limit:
                seen[sub] += 1
                kept.append(case)
        cases = kept

    return cases[:limit] if limit else cases


def completed_keys(path: str) -> set[tuple]:
    """(case_id, arm, seed) triples already present in the output file."""
    if not os.path.exists(path):
        return set()
    done = set()
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue  # a torn final line from an interrupted run
            done.add((row["case_id"], row["arm"], row["seed"]))
    return done


def set_seed(seed: int) -> None:
    """Pin Ollama's sampler for this repeat, on both LLM handles."""
    ars.fast_llm.seed = seed
    ars.gen_llm.seed = seed


def to_row(case: dict, arm: str, seed: int, state: dict) -> dict:
    """Flatten one execution into a scoreable record."""
    output = state.get("generation_output") or {}
    row = {
        "case_id": case["id"],
        "arm": arm,
        "seed": seed,
        "raw_query": case.get("raw_query", ""),
        "cleaned_context": state.get("cleaned_context", ""),
        # --- what the pipeline decided ---
        "route": state.get("route", ""),
        "threat_classification": output.get("threat_classification"),
        "legal_category": output.get("legal_category"),
        "confidence": output.get("confidence"),
        "reasoning": output.get("reasoning"),
        "consumer_mitigation_steps": output.get("consumer_mitigation_steps") or [],
        "soc_investigation_playbook": output.get("soc_investigation_playbook") or [],
        "incident_tags": state.get("incident_tags") or [],
        # --- retrieval evidence ---
        "pre_grade_meta": state.get("pre_grade_meta") or [],
        "n_retrieved": len(state.get("pre_grade_docs") or []),
        "n_kept": len(state.get("retrieved_docs") or []),
        # --- cost and control flow ---
        "revision_count": state.get("revision_count", 0),
        # Why the critic bounced the report, when it did. Needed to explain a
        # high revision rate rather than just reporting the number.
        "critic_feedback": state.get("critic_feedback", ""),
        "llm_calls": state.get("llm_calls", 0),
        "node_timings": state.get("node_timings") or {},
        "total_latency_s": state.get("total_latency_s"),
    }
    for field in _GOLD_FIELDS:
        if field in case:
            row[field] = case[field]
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the ablation sweep.")
    parser.add_argument("--arms", nargs="+", default=["full"], choices=list(ARMS))
    parser.add_argument("--seeds", nargs="+", type=int, default=[1])
    parser.add_argument("--subsets", nargs="+",
                        choices=["heldout", "ocr", "adversarial", "non_incident"])
    parser.add_argument("--per-sub-limit", type=int,
                        help="cap held-out cases per sub-category (keeps stratification)")
    parser.add_argument("--limit", type=int, help="hard cap on total cases (smoke tests)")
    parser.add_argument("--out", default=os.path.join(_RUNS_DIR, "results.jsonl"))
    parser.add_argument("--overwrite", action="store_true",
                        help="discard any existing results file instead of resuming")
    args = parser.parse_args()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    if args.overwrite and os.path.exists(args.out):
        os.remove(args.out)

    cases = select_cases(load_testset(), args.subsets, args.per_sub_limit, args.limit)
    done = completed_keys(args.out)

    todo = [
        (case, arm, seed)
        for seed in args.seeds
        for arm in args.arms
        for case in cases
        if (case["id"], arm, seed) not in done
    ]

    print(f"cases={len(cases)} arms={args.arms} seeds={args.seeds}")
    print(f"already done={len(done)}  to run={len(todo)}")
    if not todo:
        print("nothing to do")
        return

    started = time.perf_counter()
    failures = 0

    with open(args.out, "a", encoding="utf-8") as fh:
        for n, (case, arm, seed) in enumerate(todo, start=1):
            set_seed(seed)
            try:
                state = run_case(arm, case)
                row = to_row(case, arm, seed, state)
            except Exception as exc:
                # One bad case must not lose the hours already invested; record
                # the failure and keep going.
                failures += 1
                print(f"  [FAIL] {case['id']} {arm} s{seed}: {exc!r}", file=sys.stderr)
                row = {"case_id": case["id"], "arm": arm, "seed": seed, "error": repr(exc),
                       "subset": case["subset"]}

            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()  # a killed run keeps everything up to this point

            elapsed = time.perf_counter() - started
            rate = elapsed / n
            eta = rate * (len(todo) - n)
            print(f"[{n}/{len(todo)}] {case['id']:<10} {arm:<12} s{seed} "
                  f"{row.get('total_latency_s', 0) or 0:5.1f}s  eta {eta/60:5.1f}m")

    print(f"\ndone in {(time.perf_counter() - started)/60:.1f}m  failures={failures}")
    print(f"results -> {args.out}")
    print("next: python -m eval.metrics")


if __name__ == "__main__":
    main()
