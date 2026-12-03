"""Step 3 of C1: freeze one honest train / val / test split of the I4C data.

Reads  data/i4c_cyberguard/labeled.csv       (output of build_labels.py)
Writes data/i4c_cyberguard/split.csv         (id, split)  -- join on id
       data/i4c_cyberguard/split_report.txt

How:
  * Only pool == "eval" rows are split (synthetic rows stay excluded).
  * Near-duplicate groups (group_id) never cross splits, so the model cannot
    "recognise" a test complaint from a near-copy it saw in training.
  * StratifiedGroupKFold keeps every label_sub class in every split.
      stage A: 7 folds -> 1 fold = test   (~14%)
      stage B: 6 folds on the rest -> 1 fold = val (~14%), rest = train (~71%)
  * Groups bigger than BIG_GROUP_FRAC of the eval pool (the 4,159-row bank
    "hold reverse" template) are forced into train; otherwise one template
    could fill a quarter of the test set.

Freeze the output: never re-split after looking at test scores.

Run:  .venv/Scripts/python scripts/split_i4c.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

DATA_DIR = Path("data/i4c_cyberguard")
SEED = 42
TEST_FOLDS = 7          # 1/7 of the pool -> test
VAL_FOLDS = 6           # 1/6 of the remainder -> val
BIG_GROUP_FRAC = 0.01   # groups larger than this share of the pool -> train only
MIN_HELDOUT_ROWS = 5    # every class needs at least this many rows in val and test
SPLITS = ["train", "val", "test"]


def one_fold(df: pd.DataFrame, n_splits: int) -> tuple[pd.Index, pd.Index]:
    """Return (rest_index, heldout_index): the first fold of a StratifiedGroupKFold."""
    sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=SEED)
    rest_pos, held_pos = next(sgkf.split(df, df["label_sub"], df["group_id"]))
    return df.index[rest_pos], df.index[held_pos]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args()

    df = pd.read_csv(args.data_dir / "labeled.csv", dtype={"text": str, "text_norm": str})
    df = df[df["pool"] == "eval"].copy()
    log: list[str] = [f"eval pool: {len(df):,} rows, {df['label_sub'].nunique()} label_sub classes", ""]

    # --- giant groups -> train ---
    group_sizes = df.groupby("group_id")["id"].transform("size")
    is_big = group_sizes > BIG_GROUP_FRAC * len(df)
    big_groups = df.loc[is_big].groupby("group_id")["label_sub"].agg(["size", lambda s: s.value_counts().to_dict()])
    log.append(f"groups forced to train (> {BIG_GROUP_FRAC:.0%} of pool = {BIG_GROUP_FRAC * len(df):,.0f} rows):")
    for gid, row in big_groups.iterrows():
        log.append(f"  g{gid}  n={row.iloc[0]:,}  {row.iloc[1]}")
    log.append("")

    # --- two-stage StratifiedGroupKFold ---
    df["split"] = "train"
    rest = df[~is_big]
    trainval_idx, test_idx = one_fold(rest, TEST_FOLDS)
    df.loc[test_idx, "split"] = "test"
    _, val_idx = one_fold(rest.loc[trainval_idx], VAL_FOLDS)
    df.loc[val_idx, "split"] = "val"

    # --- checks (fail loudly) ---
    groups_per_split = df.groupby("group_id")["split"].nunique()
    leaked_groups = groups_per_split[groups_per_split > 1]
    assert leaked_groups.empty, f"{len(leaked_groups)} group_ids appear in more than one split"

    texts_per_split = df.groupby("text_norm")["split"].nunique()
    leaked_texts = texts_per_split[texts_per_split > 1]
    assert leaked_texts.empty, f"{len(leaked_texts)} texts appear in more than one split"

    counts = pd.crosstab(df["label_sub"], df["split"]).reindex(columns=SPLITS, fill_value=0)
    thin = counts[(counts["val"] < MIN_HELDOUT_ROWS) | (counts["test"] < MIN_HELDOUT_ROWS)]
    assert thin.empty, f"classes with < {MIN_HELDOUT_ROWS} rows in val or test:\n{thin}"
    log.append("checks passed: no group or text crosses splits; "
               f"every class has >= {MIN_HELDOUT_ROWS} rows in val and test")
    log.append("")

    # --- report ---
    sizes = df["split"].value_counts().reindex(SPLITS)
    summary = pd.DataFrame({
        "rows": sizes,
        "pct": (sizes / len(df) * 100).round(1),
        "boilerplate_pct": (df.groupby("split")["is_boilerplate"].mean() * 100).reindex(SPLITS).round(1),
        "catch_all_pct": (df.groupby("split")["is_catch_all"].mean() * 100).reindex(SPLITS).round(1),
        "groups": df.groupby("split")["group_id"].nunique().reindex(SPLITS),
    })
    log.append("=== split sizes ===")
    log.append(summary.to_string())
    log.append("")

    shares = (counts / counts.sum() * 100).round(2)
    gap = (shares["train"] - shares["test"]).abs()
    log.append(f"largest train-vs-test class-share gap: {gap.max():.2f} points ({gap.idxmax()})")
    log.append("")
    log.append("=== rows per label_sub (count | % of split) ===")
    table = counts.join(shares.add_suffix("_%")).sort_values("train", ascending=False)
    log.append(table.to_string())
    log.append("")
    cat_counts = pd.crosstab(df["label_cat"], df["split"]).reindex(columns=SPLITS, fill_value=0)
    log.append("=== rows per label_cat ===")
    log.append(cat_counts.sort_values("train", ascending=False).to_string())

    out_csv = args.data_dir / "split.csv"
    df[["id", "split"]].sort_values("id").to_csv(out_csv, index=False)

    report = "\n".join(log)
    (args.data_dir / "split_report.txt").write_text(report, encoding="utf-8")
    print(report)
    print(f"\nwrote {out_csv} and {args.data_dir / 'split_report.txt'}")


if __name__ == "__main__":
    main()
