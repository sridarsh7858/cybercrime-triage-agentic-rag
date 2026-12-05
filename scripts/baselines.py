"""Step 4 of C1: honest non-LLM baselines on the frozen I4C split.

Reads  data/i4c_cyberguard/labeled.csv   (output of build_labels.py)
       data/i4c_cyberguard/split.csv     (output of split_i4c.py, frozen)
Writes data/i4c_cyberguard/baselines/
         baseline_report.txt             headline table + per-class F1
         per_class_f1.csv
         test_predictions.csv            id, true, majority, tfidf_lr
         tfidf_lr.joblib                 fitted pipeline (vectoriser + model)

Baselines
  1. majority  : always predict the most common train label (floor to beat).
  2. tfidf_lr  : TF-IDF (word 1-2 grams + char 2-5 grams) -> LogisticRegression,
                 class_weight="balanced". C is tuned on VAL only; TEST is
                 scored exactly once with the chosen C.

Headline metric: macro-F1 on label_sub, reported in 4 views
  all test rows / excluding boilerplate  x  with / without other_cyber_crime.
"Without other_cyber_crime" drops rows whose TRUE label is the catch-all and
averages F1 over the remaining classes only (a prediction of the catch-all on
a real class still counts as a miss).

Run:  .venv/Scripts/python scripts/baselines.py
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score

DATA_DIR = Path("data/i4c_cyberguard")
SEED = 42
C_GRID = [2.0]  # full grid [0.5, 1, 2, 4, 8] tuned on val in run.log; C=2 won
TEXT_COL = "text_norm"
LABEL = "label_sub"


class TfidfLR:
    """Word + char TF-IDF features feeding one logistic regression."""

    def __init__(self, C: float = 1.0):
        self.word = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=200_000,
                                    sublinear_tf=True)
        self.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3,
                                    max_features=300_000, sublinear_tf=True)
        self.C = C
        self.clf: LogisticRegression | None = None

    def fit_features(self, texts: pd.Series):
        return hstack([self.word.fit_transform(texts), self.char.fit_transform(texts)]).tocsr()

    def features(self, texts: pd.Series):
        return hstack([self.word.transform(texts), self.char.transform(texts)]).tocsr()

    def fit_model(self, X, y, C: float) -> "TfidfLR":
        self.C = C
        self.clf = LogisticRegression(C=C, class_weight="balanced", max_iter=2000,
                                      random_state=SEED)
        self.clf.fit(X, y)
        return self

    def predict(self, texts: pd.Series) -> np.ndarray:
        return self.clf.predict(self.features(texts))


def macro_f1(y_true: pd.Series, y_pred: np.ndarray, labels: list[str]) -> float:
    return f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)


def four_views(test: pd.DataFrame, pred: np.ndarray, all_labels: list[str],
               real_labels: list[str]) -> dict[str, float]:
    """macro-F1 in the 4 reporting views + accuracy on all rows."""
    pred = pd.Series(pred, index=test.index)
    out = {"acc_all": accuracy_score(test[LABEL], pred)}
    for view, mask in [("all", pd.Series(True, index=test.index)),
                       ("no_boiler", ~test["is_boilerplate"])]:
        t = test[mask]
        out[f"f1_{view}"] = macro_f1(t[LABEL], pred[t.index], all_labels)
        t = t[~t["is_catch_all"]]
        out[f"f1_{view}_no_other"] = macro_f1(t[LABEL], pred[t.index], real_labels)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    out_dir = args.data_dir / "baselines"
    out_dir.mkdir(exist_ok=True)

    df = pd.read_csv(args.data_dir / "labeled.csv", dtype={"text": str, "text_norm": str})
    split = pd.read_csv(args.data_dir / "split.csv")
    df = df.merge(split, on="id", how="inner")
    df[TEXT_COL] = df[TEXT_COL].fillna("")
    train, val, test = (df[df["split"] == s] for s in ["train", "val", "test"])

    all_labels = sorted(df[LABEL].unique())
    catch_all = set(df.loc[df["is_catch_all"], LABEL])
    real_labels = [l for l in all_labels if l not in catch_all]
    log = [f"train {len(train):,} | val {len(val):,} | test {len(test):,} | "
           f"{len(all_labels)} classes ({len(catch_all)} catch-all: {sorted(catch_all)})", ""]

    # --- 1. majority class ---
    majority = train[LABEL].value_counts().idxmax()
    maj_pred = np.full(len(test), majority, dtype=object)
    log.append(f"majority class (from train): {majority}")

    # --- 2. TF-IDF + LogReg: tune C on val ---
    model = TfidfLR()
    t0 = time.time()
    X_train = model.fit_features(train[TEXT_COL])
    X_val = model.features(val[TEXT_COL])
    log.append(f"features: {X_train.shape[1]:,} ({time.time() - t0:.0f}s)")
    log.append("")
    log.append("=== C tuning on VAL (macro-F1, all val rows) ===")
    best_c, best_f1 = None, -1.0
    for c in C_GRID:
        t0 = time.time()
        model.fit_model(X_train, train[LABEL], c)
        f1 = macro_f1(val[LABEL], model.clf.predict(X_val), all_labels)
        log.append(f"  C={c:<4}  val macro-F1={f1:.4f}  ({time.time() - t0:.0f}s)")
        print(log[-1], flush=True)
        if f1 > best_f1:
            best_c, best_f1 = c, f1
    log.append(f"chosen C={best_c} (val macro-F1 {best_f1:.4f})")
    log.append("")
    if model.C != best_c:
        model.fit_model(X_train, train[LABEL], best_c)

    # --- score TEST once ---
    lr_pred = model.predict(test[TEXT_COL])
    rows = {"majority": four_views(test, maj_pred, all_labels, real_labels),
            "tfidf_lr": four_views(test, lr_pred, all_labels, real_labels)}
    table = pd.DataFrame(rows).T[["f1_all", "f1_all_no_other", "f1_no_boiler",
                                  "f1_no_boiler_no_other", "acc_all"]]
    n_boiler = int(test["is_boilerplate"].sum())
    n_other = int(test["is_catch_all"].sum())
    log.append(f"=== TEST (scored once) | {len(test):,} rows, {n_boiler:,} boilerplate, "
               f"{n_other:,} catch-all ===")
    log.append("columns: macro-F1 all rows | all, no other_cyber_crime | excl boilerplate | "
               "excl boilerplate, no other | accuracy")
    log.append(table.round(4).to_string())
    log.append("")

    # --- per-class F1 (tfidf_lr) ---
    per_class = pd.DataFrame({
        "support_train": train[LABEL].value_counts(),
        "support_test": test[LABEL].value_counts(),
        "f1_tfidf_lr": pd.Series(f1_score(test[LABEL], lr_pred, labels=all_labels,
                                          average=None, zero_division=0), index=all_labels),
    }).reindex(all_labels).fillna(0).sort_values("f1_tfidf_lr", ascending=False)
    per_class[["support_train", "support_test"]] = per_class[["support_train", "support_test"]].astype(int)
    log.append("=== per-class F1 on TEST (tfidf_lr) ===")
    log.append(per_class.round(3).to_string())

    # --- save ---
    per_class.to_csv(out_dir / "per_class_f1.csv")
    pd.DataFrame({"id": test["id"].values, "true": test[LABEL].values,
                  "majority": maj_pred, "tfidf_lr": lr_pred}).to_csv(
        out_dir / "test_predictions.csv", index=False)
    joblib.dump(model, out_dir / "tfidf_lr.joblib", compress=3)
    report = "\n".join(log)
    (out_dir / "baseline_report.txt").write_text(report, encoding="utf-8")
    print(report)
    print(f"\nwrote {out_dir}/ (report, per_class_f1.csv, test_predictions.csv, tfidf_lr.joblib)")


if __name__ == "__main__":
    main()
