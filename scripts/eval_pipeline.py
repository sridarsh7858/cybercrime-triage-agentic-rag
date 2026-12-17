"""End-to-end pipeline check: one VAL complaint per class (all 29) + latency (C14, step 28.5).

    uv run python scripts/eval_pipeline.py              # 1 per class
    uv run python scripts/eval_pipeline.py --per-class 3

For each sampled complaint the full LangGraph pipeline runs and we check:
  * intent = complaint (a real complaint must never be dropped)
  * predicted label (correct or not; tiny sample, so this is a sanity check,
    the real classifier numbers are in eval_c7 / eval_retrieval)
  * citizen AND cyber-cell steps present, and EVERY step has an authority,
    a pinpoint cite and an https URL ("zero uncited actions")
  * no node errors, and per-node latency
Output: data/i4c_cyberguard/c14/pipeline_check.csv + pipeline_report.txt
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from eval_c7 import load_split  # noqa: E402

from app import taxonomy  # noqa: E402
from app.pipeline.graph import run  # noqa: E402

OUT = ROOT / "data/i4c_cyberguard/c14"


def cited(step: dict) -> bool:
    return bool(step.get("authority") and step.get("cite") and str(step.get("url", "")).startswith("https://"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=1)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    val = load_split("val")
    val = val[(val["n_words"].between(25, 200)) & (~val["is_boilerplate"].astype(bool))]
    sample = (val.groupby("label_sub", group_keys=False)
                 .apply(lambda g: g.sample(min(len(g), args.per_class), random_state=7)))
    print(f"{len(sample)} complaints, {sample['label_sub'].nunique()} classes", flush=True)

    recs, timings = [], []
    for i, r in enumerate(sample.itertuples(), 1):
        t0 = time.time()
        out = run(r.text)
        plan = out.get("plan") or {}
        steps = (plan.get("citizen") or []) + (plan.get("cyber_cell") or [])
        pred = (out.get("classification") or {}).get("label")
        recs.append({
            "id": r.id, "true": r.label_sub, "pred": pred, "correct": pred == r.label_sub,
            "same_category": bool(pred) and taxonomy.cat_of(pred) == r.label_cat,
            "intent": out.get("intent"), "route_by": (out.get("route") or {}).get("source"),
            "n_citizen": len(plan.get("citizen") or []), "n_cyber": len(plan.get("cyber_cell") or []),
            "all_cited": all(cited(s) for s in steps) if steps else False,
            "priority": (out.get("summary") or {}).get("priority"),
            "knn": out.get("knn_label"), "class_source": (out.get("classification") or {}).get("source"),
            "errors": "; ".join(out.get("errors") or []), "seconds": round(time.time() - t0, 1),
        })
        timings.append(out.get("timings") or {})
        print(f"  {i}/{len(sample)} {r.label_sub} -> {pred} ({recs[-1]['seconds']}s)", flush=True)

    df = pd.DataFrame(recs)
    df.to_csv(OUT / "pipeline_check.csv", index=False)
    tm = pd.DataFrame(timings).mean().round(0)
    gaps = df[(df["n_citizen"] == 0) | (df["n_cyber"] == 0) | (~df["all_cited"])]
    lines = [
        f"End-to-end pipeline check - {len(df)} VAL complaints, {df['true'].nunique()} classes "
        f"(25-200 words, no boilerplate, seed 7)",
        f"routed as complaint:            {(df['intent'] == 'complaint').mean():.1%}",
        f"exact label correct:            {df['correct'].mean():.1%}   (sanity only, tiny sample)",
        f"same category:                  {df['same_category'].mean():.1%}",
        f"cases with citizen steps:       {(df['n_citizen'] > 0).mean():.1%}  (mean {df['n_citizen'].mean():.1f})",
        f"cases with cyber-cell steps:    {(df['n_cyber'] > 0).mean():.1%}  (mean {df['n_cyber'].mean():.1f})",
        f"every step cited:               {df['all_cited'].mean():.1%}",
        f"node errors:                    {(df['errors'] != '').sum()}",
        f"LLM fallbacks (classifier):     {(df['class_source'] != 'llm').sum()}",
        f"mean seconds per complaint:     {df['seconds'].mean():.1f}",
        "", "mean ms per node:", tm.to_string(),
        "", "per class:", df[["true", "pred", "correct", "n_citizen", "n_cyber", "all_cited", "priority"]]
        .to_string(index=False),
    ]
    if len(gaps):
        lines += ["", "GAPS (no steps for an audience, or an uncited step):", gaps.to_string(index=False)]
    report = "\n".join(lines)
    print(report)
    (OUT / "pipeline_report.txt").write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
