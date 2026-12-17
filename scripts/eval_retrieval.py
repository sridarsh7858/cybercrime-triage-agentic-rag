"""C6 evaluation on VAL: does retrieval find similar cases, and does it help the classifier?

    uv run python scripts/eval_retrieval.py                  # retrieval metrics, all 4 modes (no LLM)
    uv run python scripts/eval_retrieval.py --llm            # + LLM shortlist classifier WITH retrieval
    uv run python scripts/eval_retrieval.py --llm --retrieve-mode hybrid

Uses the SAME stratified VAL sample as scripts/eval_c7.py (seed 42, n=500,
min 10 per class -> 627 rows), so the numbers sit next to the C7 table:
flat 0.162 / two_step 0.173 / shortlist k=5 0.195 / TF-IDF 0.329 (same rows).

Retrieval metrics per mode (bm25 | vector | hybrid | hybrid_rerank), k = 4:
  hit@4       share of queries with at least one same-label case in the top 4
  MRR@4       mean of 1/rank of the first same-label case (0 if none)
  kNN macro-F1 / acc   the majority label of the 4 cases used as a classifier
  shortlist recall     true label in TF-IDF top-5 UNION the 4 case labels
                       (TF-IDF top-5 alone = baseline row)
  ms/query    mean latency
Outputs: data/i4c_cyberguard/c6/retrieval_report.txt (+ per-row CSVs).
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from eval_c7 import load_split, stratified_sample  # noqa: E402
from sklearn.metrics import accuracy_score, f1_score  # noqa: E402

from app import config, taxonomy  # noqa: E402
from app.services.classify import Classifier  # noqa: E402
from app.services.retrieve import MODES, HybridRetriever, knn_vote  # noqa: E402
from app.services.shortlist import TfidfShortlister  # noqa: E402

OUT = ROOT / "data/i4c_cyberguard/c6"
LABEL = "label_sub"


def macro(y, p):
    return f1_score(y, p, labels=taxonomy.LABEL_IDS, average="macro", zero_division=0)


def retrieval_metrics(rows, retriever, tfidf, mode, k=4):
    recs = []
    for r in rows.itertuples():
        t0 = time.perf_counter()
        hits = retriever.search(r.text, k=k, mode=mode)
        ms = (time.perf_counter() - t0) * 1000
        labels = [h.label for h in hits]
        true = getattr(r, LABEL)
        first = next((i for i, l in enumerate(labels, 1) if l == true), None)
        top5 = tfidf.top_k(r.text, 5)
        recs.append({"id": r.id, "true": true, "knn": knn_vote(hits) or taxonomy.CATCH_ALL,
                     "hit": first is not None, "rr": 1 / first if first else 0.0,
                     "in_top5": true in top5, "in_union": true in set(top5) | set(labels),
                     "hit_labels": "|".join(labels), "hit_ids": "|".join(h.id for h in hits),
                     "ms": round(ms)})
    df = pd.DataFrame(recs)
    df.to_csv(OUT / f"retrieval_{mode}.csv", index=False)
    return {"mode": mode, "hit@4": df["hit"].mean(), "MRR@4": df["rr"].mean(),
            "knn_macroF1": macro(df["true"], df["knn"]), "knn_acc": accuracy_score(df["true"], df["knn"]),
            "shortlist_recall": df["in_union"].mean(), "tfidf_top5_recall": df["in_top5"].mean(),
            "ms_per_query": df["ms"].mean()}


def llm_run(rows, retriever, tfidf, mode, out_csv: Path):
    clf = Classifier("shortlist", shortlister=tfidf, k=5)
    done = set(pd.read_csv(out_csv)["id"]) if out_csv.exists() else set()
    todo = rows[~rows["id"].isin(done)]
    print(f"LLM+retrieval ({mode}): {len(done)} done, {len(todo)} to go -> {out_csv}", flush=True)
    with out_csv.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "true", "pred", "source", "candidates", "seconds"])
        if not done:
            w.writeheader()
        t_start = time.time()
        for i, r in enumerate(todo.itertuples(), 1):
            t0 = time.time()
            hits = retriever.search(r.text, mode=mode)
            c = clf.classify(r.text, extra_candidates=[h.label for h in hits],
                             examples=[(h.text, h.label) for h in hits])
            w.writerow({"id": r.id, "true": getattr(r, LABEL), "pred": c.label, "source": c.source,
                        "candidates": "|".join(c.candidates), "seconds": round(time.time() - t0, 2)})
            f.flush()
            if i % 25 == 0 or i == len(todo):
                rate = (time.time() - t_start) / i
                print(f"  {i}/{len(todo)} {rate:.1f}s/row eta {rate * (len(todo) - i) / 60:.0f} min",
                      flush=True)
    return pd.read_csv(out_csv, keep_default_na=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modes", default="all", help="comma list or 'all'")
    ap.add_argument("--llm", action="store_true", help="also run the LLM shortlist classifier")
    ap.add_argument("--retrieve-mode", default="hybrid_rerank", help="mode used with --llm")
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--min-per-class", type=int, default=10)
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    rows = stratified_sample(load_split("val"), args.n, args.min_per_class)
    retriever, tfidf = HybridRetriever(), TfidfShortlister.load()
    tf_pred = [tfidf.top_k(t, 1)[0] for t in rows["text"]]
    lines = [f"C6 retrieval eval - VAL stratified sample n={len(rows)} (seed 42), index={config.INDEX_DIR}",
             f"TF-IDF top-1 on these rows: macro-F1 {macro(rows[LABEL], tf_pred):.3f}  "
             f"acc {accuracy_score(rows[LABEL], tf_pred):.3f}", ""]

    modes = MODES if args.modes == "all" else args.modes.split(",")
    table = []
    for m in modes:
        print(f"mode {m} ...", flush=True)
        table.append(retrieval_metrics(rows, retriever, tfidf, m))
    df = pd.DataFrame(table)
    lines.append(df.to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    if args.llm:
        out_csv = OUT / f"val_shortlist_retrieval_{args.retrieve_mode}_{config.OLLAMA_MODEL}.csv"
        pred = llm_run(rows, retriever, tfidf, args.retrieve_mode, out_csv)
        lines += ["", f"LLM shortlist + retrieval ({args.retrieve_mode}), {config.OLLAMA_MODEL}: "
                      f"macro-F1 {macro(pred['true'], pred['pred']):.3f}  "
                      f"acc {accuracy_score(pred['true'], pred['pred']):.3f}  "
                      f"fallback {(pred['source'] != 'llm').mean():.1%}  "
                      f"(C7 shortlist without retrieval: 0.195)"]

    report = "\n".join(lines)
    print(report)
    (OUT / "retrieval_report.txt").write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
