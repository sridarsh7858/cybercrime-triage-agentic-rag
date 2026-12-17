"""Learning curve for TF-IDF + LogReg: does more training data still help?

Trains the baseline model (same features, C=2, balanced class weights) on growing
fractions of TRAIN and scores each on VAL (test is never touched). Subsets are drawn
by template group (group_id), so near-duplicate rows never split across fractions
unevenly, and each smaller subset is contained in the larger ones.

If val macro-F1 is still rising between 75% and 100%, more (similar) data would help.
If it has flattened, the limit is label noise / class overlap, not data volume.

Usage:  uv run python scripts/learning_curve.py
Output: data/i4c_cyberguard/baselines/learning_curve.txt (+ .csv)
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from baselines import DATA_DIR, LABEL, SEED, TEXT_COL, TfidfLR

FRACTIONS = [0.10, 0.25, 0.50, 0.75, 1.00]
C = 2.0


def main() -> None:
    df = pd.read_csv(DATA_DIR / "labeled.csv", dtype={"text": str, "text_norm": str})
    df = df.merge(pd.read_csv(DATA_DIR / "split.csv"), on="id", how="inner")
    df[TEXT_COL] = df[TEXT_COL].fillna("")
    train, val = df[df["split"] == "train"], df[df["split"] == "val"]
    labels = sorted(df[LABEL].unique())

    # nested subsets: shuffle groups once, take the first X% of rows in that order
    groups = train["group_id"].drop_duplicates().sample(frac=1.0, random_state=SEED)
    order = {g: i for i, g in enumerate(groups)}
    train = train.assign(_o=train["group_id"].map(order)).sort_values("_o")

    rows, lines = [], [f"train {len(train):,} rows | val {len(val):,} rows | C={C}", ""]
    for frac in FRACTIONS:
        sub = train.iloc[: int(round(len(train) * frac))]
        t0 = time.time()
        model = TfidfLR()
        model.fit_model(model.fit_features(sub[TEXT_COL]), sub[LABEL], C)
        pred = model.predict(val[TEXT_COL])
        cat_t = val[LABEL].str.split("/").str[0]
        cat_p = pd.Series(pred, index=val.index).str.split("/").str[0]
        r = {
            "frac": frac, "n_train": len(sub),
            "classes_seen": sub[LABEL].nunique(),
            "macro_f1": f1_score(val[LABEL], pred, labels=labels, average="macro", zero_division=0),
            "weighted_f1": f1_score(val[LABEL], pred, average="weighted", zero_division=0),
            "acc": accuracy_score(val[LABEL], pred),
            "cat_macro_f1": f1_score(cat_t, cat_p, average="macro", zero_division=0),
            "cat_weighted_f1": f1_score(cat_t, cat_p, average="weighted", zero_division=0),
            "secs": round(time.time() - t0),
        }
        rows.append(r)
        print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}, flush=True)

    res = pd.DataFrame(rows)
    res.to_csv(DATA_DIR / "baselines" / "learning_curve.csv", index=False)
    lines.append(res.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    gain = res["macro_f1"].iloc[-1] - res["macro_f1"].iloc[-2]
    lines += ["", f"macro-F1 gain from 75% -> 100% of train: {gain:+.4f}"]
    (DATA_DIR / "baselines" / "learning_curve.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    np.random.seed(SEED)
    main()
