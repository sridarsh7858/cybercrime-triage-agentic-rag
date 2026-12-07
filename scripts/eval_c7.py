"""C7 eval: constrained LLM classification vs the TF-IDF baseline, on the SAME rows.

Runs one classifier design (flat | two_step | shortlist) over a stratified
sample of VAL, saves every prediction, and writes a report comparing it with
the TF-IDF+LogReg baseline scored on exactly those rows.

Sample: each class gets max(--min-per-class, its proportional share of --n),
capped by what exists. The floor keeps per-class F1 from resting on 1-2 rows;
because the sample is not purely proportional, compare against the TF-IDF
number in THIS report, not against the 0.301 from the full test set.

Rules (same as C1): choose the design on VAL. --split test is refused unless
--final is given, and should be run once, with the chosen design.

Predictions are appended row by row to the CSV, so an interrupted run resumes
where it stopped (same args -> same file).

Run:
  .venv/Scripts/python scripts/eval_c7.py --mode flat --n 500
  .venv/Scripts/python scripts/eval_c7.py --mode shortlist --k 5 --n 500
  .venv/Scripts/python scripts/eval_c7.py --mode two_step --n 500
Outputs: data/i4c_cyberguard/c7/<split>_<mode>[_k<k>]_<model>_n<n>.{csv,txt}
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

import __main__
import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from baselines import LABEL, TfidfLR, four_views  # noqa: E402

from app import config  # noqa: E402
from app.services.classify import Classifier  # noqa: E402
from app.services.shortlist import DEFAULT_PATH, TfidfShortlister  # noqa: E402

DATA_DIR = ROOT / "data/i4c_cyberguard"
OUT_DIR = DATA_DIR / "c7"
SEED = 42


def export_tfidf_components(path: Path = ROOT / DEFAULT_PATH) -> None:
    """Save the baseline's plain sklearn parts so app/ can load them without scripts/."""
    if path.exists():
        return
    __main__.TfidfLR = TfidfLR  # the baseline was pickled from baselines.py run as __main__
    model = joblib.load(DATA_DIR / "baselines/tfidf_lr.joblib")
    joblib.dump({"word": model.word, "char": model.char, "clf": model.clf}, path, compress=3)
    print(f"exported {path}")


def stratified_sample(df: pd.DataFrame, n: int, min_per_class: int) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    share = df[LABEL].value_counts(normalize=True)
    parts = []
    for label, group in df.groupby(LABEL):
        quota = min(len(group), max(min_per_class, round(n * share[label])))
        parts.append(group.loc[rng.choice(group.index, size=quota, replace=False)])
    return pd.concat(parts).sort_values("id")


def load_split(split: str) -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "labeled.csv", dtype={"text": str, "text_norm": str})
    df = df.merge(pd.read_csv(DATA_DIR / "split.csv"), on="id")
    df["text"] = df["text"].fillna("")
    df["text_norm"] = df["text_norm"].fillna("")
    return df[df["split"] == split]


def run(rows: pd.DataFrame, clf: Classifier, out_csv: Path) -> pd.DataFrame:
    done = set(pd.read_csv(out_csv)["id"]) if out_csv.exists() else set()
    todo = rows[~rows["id"].isin(done)]
    print(f"{len(done)} already done, {len(todo)} to go -> {out_csv}", flush=True)
    fields = ["id", "true", "pred", "source", "category", "candidates", "reason", "seconds"]
    with out_csv.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if not done:
            writer.writeheader()
        t_start = time.time()
        for i, row in enumerate(todo.itertuples(), 1):
            t0 = time.time()
            res = clf.classify(row.text)
            writer.writerow({"id": row.id, "true": getattr(row, LABEL), "pred": res.label,
                             "source": res.source, "category": res.category or "",
                             "candidates": "|".join(res.candidates), "reason": res.reason,
                             "seconds": round(time.time() - t0, 2)})
            f.flush()
            if i % 25 == 0 or i == len(todo):
                rate = (time.time() - t_start) / i
                print(f"  {i}/{len(todo)}  {rate:.1f}s/row  eta {rate * (len(todo) - i) / 60:.0f} min",
                      flush=True)
    return pd.read_csv(out_csv, keep_default_na=False)


def report(rows: pd.DataFrame, preds: pd.DataFrame, tfidf: TfidfShortlister, args) -> str:
    rows = rows.set_index("id").loc[preds["id"]].reset_index()
    all_labels = sorted(rows[LABEL].unique().tolist() + [l for l in tfidf.clf.classes_
                                                          if l not in set(rows[LABEL])])
    catch_all = {"other_cyber_crime/general"}
    real = [l for l in all_labels if l not in catch_all]

    proba = tfidf.proba(rows["text_norm"].tolist())
    tfidf_pred = tfidf.clf.classes_[proba.argmax(1)]
    llm_pred = preds["pred"].to_numpy()

    table = pd.DataFrame({"llm_" + args.mode: four_views(rows, llm_pred, all_labels, real),
                          "tfidf_lr (same rows)": four_views(rows, tfidf_pred, all_labels, real)}).T
    table = table[["f1_all", "f1_all_no_other", "f1_no_boiler", "f1_no_boiler_no_other", "acc_all"]]

    out = [f"C7 eval | split={args.split} mode={args.mode}"
           + (f" k={args.k}" if args.mode == "shortlist" else "")
           + f" model={args.model} | {len(rows)} rows, {rows[LABEL].nunique()} classes "
             f"(min {args.min_per_class}/class)", ""]
    out.append("macro-F1 views: all | all, no other_cyber_crime | excl boilerplate | "
               "excl boilerplate, no other | accuracy")
    out.append(table.round(4).to_string())
    out.append("")

    src = preds["source"].value_counts()
    out.append(f"answer source: {src.to_dict()}  (fallback rate "
               f"{1 - src.get('llm', 0) / len(preds):.1%})")
    out.append(f"latency: mean {preds['seconds'].mean():.2f}s, p90 {preds['seconds'].quantile(.9):.2f}s per row")
    ranks = np.argsort(-proba, axis=1)
    true_idx = np.searchsorted(tfidf.clf.classes_, rows[LABEL])
    for k in (1, 3, 5, 8):
        recall = (ranks[:, :k] == true_idx[:, None]).any(1).mean()
        out.append(f"TF-IDF recall@{k} (true label in its top {k}): {recall:.1%}")
    out.append("")

    per = pd.DataFrame({
        "n": rows[LABEL].value_counts(),
        "f1_llm": pd.Series(_f1(rows[LABEL], llm_pred, all_labels), index=all_labels),
        "f1_tfidf": pd.Series(_f1(rows[LABEL], tfidf_pred, all_labels), index=all_labels),
    }).reindex(all_labels).fillna(0)
    per["n"] = per["n"].astype(int)
    per["diff"] = per["f1_llm"] - per["f1_tfidf"]
    out.append("=== per-class F1 (sorted by LLM - TF-IDF) ===")
    out.append(per.sort_values("diff", ascending=False).round(3).to_string())
    out.append("")

    wrong = preds[preds["true"] != preds["pred"]]
    out.append(f"=== top confusions (true -> pred), {len(wrong)} errors ===")
    out.append(wrong.groupby(["true", "pred"]).size().sort_values(ascending=False)
               .head(15).to_string())
    return "\n".join(out)


def _f1(y_true, y_pred, labels):
    from sklearn.metrics import f1_score
    return f1_score(y_true, y_pred, labels=labels, average=None, zero_division=0)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--mode", choices=["flat", "two_step", "shortlist"], default="flat")
    p.add_argument("--k", type=int, default=5, help="shortlist size (mode=shortlist)")
    p.add_argument("--n", type=int, default=500)
    p.add_argument("--min-per-class", type=int, default=10)
    p.add_argument("--split", choices=["val", "test"], default="val")
    p.add_argument("--final", action="store_true", help="required for --split test")
    p.add_argument("--model", default=config.OLLAMA_MODEL)
    args = p.parse_args()
    if args.split == "test" and not args.final:
        sys.exit("test is scored ONCE with the design chosen on val: add --final to confirm")

    config.OLLAMA_MODEL = args.model
    OUT_DIR.mkdir(exist_ok=True)
    export_tfidf_components()
    tfidf = TfidfShortlister.load(ROOT / DEFAULT_PATH)

    rows = stratified_sample(load_split(args.split), args.n, args.min_per_class)
    tag = (f"{args.split}_{args.mode}" + (f"_k{args.k}" if args.mode == "shortlist" else "")
           + f"_{args.model.replace(':', '-').replace('/', '-')}_n{args.n}")
    clf = Classifier(args.mode, shortlister=tfidf, k=args.k)
    preds = run(rows, clf, OUT_DIR / f"{tag}.csv")

    text = report(rows, preds, tfidf, args)
    (OUT_DIR / f"{tag}.txt").write_text(text, encoding="utf-8")
    print(text)
    print(f"\nwrote {OUT_DIR / (tag + '.txt')}")


if __name__ == "__main__":
    main()
