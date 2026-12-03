"""Step 1 of C1: clean the I4C CyberGuard complaints into one trustworthy table.

Reads  data/i4c_cyberguard/train.csv + test.csv  (raw, as downloaded)
Writes data/i4c_cyberguard/clean.csv              (one row per unique complaint)
       data/i4c_cyberguard/clean_report.txt       (row counts per step + class counts)

No splitting and no class merging here -- those are steps 2 and 3.

Run:  .venv/Scripts/python scripts/clean_i4c.py
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

RAW_DIR = Path("data/i4c_cyberguard")
MIN_WORDS = 5

# Real NCRP rows had ALL punctuation (and digits) stripped upstream. The only
# rows that still contain sentence punctuation are LLM-written synthetic ones:
# all 4,869 "Cyber Attack/ Dependent Crimes" rows plus the 4 "Crime Against
# Women & Children" rows (whose texts are about hacked accounts, i.e. their
# labels do not even match). Punctuation separates them perfectly, so we use it
# instead of a category name.
SYNTHETIC_PATTERN = re.compile(r"[.,'!?]")

# Bank-forwarded template: "fraud through upi ... please hold reverse total
# amount in the complaint account and take necessary action".
BOILERPLATE_PATTERN = re.compile(r"hold\s+reverse|take necessary action")


def normalise(text: str) -> str:
    """Key used for dedup: lowercase, punctuation -> space, collapse whitespace.

    Real rows already have digits and punctuation stripped, so this mostly
    lowercases them; it also lets the synthetic rows (which kept punctuation)
    dedupe the same way.
    """
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def clean_label(value) -> str | None:
    if pd.isna(value):
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value or None


def resolve_conflicts(df: pd.DataFrame, log: list[str]) -> pd.DataFrame:
    """Collapse duplicate texts to one row each.

    Rule: if every copy of a text has the same (category, sub_category) keep one.
    If the copies disagree, keep the label that holds a strict majority of the
    copies; if no label has a strict majority (e.g. a 1-vs-1 tie), drop the text,
    because we cannot tell which label is right.
    """
    df = df.copy()
    df["label"] = df["category"] + " || " + df["sub_category"]

    counts = df.groupby(["text_norm", "label"]).size().rename("n").reset_index()
    totals = counts.groupby("text_norm")["n"].transform("sum")
    n_labels = counts.groupby("text_norm")["label"].transform("nunique")
    counts["share"] = counts["n"] / totals

    conflicting = counts.loc[n_labels > 1, "text_norm"].nunique()
    winners = counts[counts["share"] > 0.5]
    dropped_ties = conflicting - winners.loc[
        winners["text_norm"].isin(counts.loc[n_labels > 1, "text_norm"]), "text_norm"
    ].nunique()

    log.append(f"  texts with conflicting labels      : {conflicting:,}")
    log.append(f"    resolved by strict majority      : {conflicting - dropped_ties:,}")
    log.append(f"    dropped (no majority / tie)      : {dropped_ties:,}")

    # Keep the first raw row that carries the winning label (preserves original text).
    keep = df.merge(winners[["text_norm", "label", "n"]], on=["text_norm", "label"])
    keep = keep.drop_duplicates("text_norm", keep="first")
    keep = keep.rename(columns={"n": "dup_count"})
    keep["dup_count"] = keep["text_norm"].map(df.groupby("text_norm").size())
    return keep.drop(columns="label")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    args = parser.parse_args()
    raw_dir: Path = args.raw_dir

    log: list[str] = []

    def step(name: str, frame: pd.DataFrame) -> None:
        log.append(f"{name:<38}: {len(frame):,} rows")

    # 1. Load both files with a real CSV parser (text fields span multiple lines).
    frames = []
    for split in ("train", "test"):
        part = pd.read_csv(raw_dir / f"{split}.csv", dtype=str, keep_default_na=True)
        part["source"] = split
        frames.append(part)
    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns={"crimeaditionalinfo": "text"})
    step("1. loaded train + test", df)

    # 2. Normalise labels and text.
    df["category"] = df["category"].map(clean_label)
    df["sub_category"] = df["sub_category"].map(clean_label)
    df["text"] = df["text"].fillna("")
    df["text_norm"] = df["text"].map(normalise)
    df["n_words"] = df["text_norm"].str.split().str.len().fillna(0).astype(int)

    # 3. Drop unusable rows.
    df = df[df["category"].notna()]
    step("2. has a category", df)
    df = df[df["text_norm"] != ""]
    step("3. non-empty text", df)
    df = df[df["n_words"] >= MIN_WORDS]
    step(f"4. at least {MIN_WORDS} words", df)

    # 4a. Null sub_category only happens for the sexual-content categories.
    #     Fill it so every row has a label; flag it so we can still find them.
    df["is_null_sub"] = df["sub_category"].isna()
    df["sub_category"] = df["sub_category"].fillna(df["category"] + " (general)")

    # 4b. Dedupe on normalised text, resolving label conflicts.
    before = len(df)
    df = resolve_conflicts(df, log)
    step("5. deduplicated", df)
    log.append(f"  duplicate rows removed             : {before - len(df):,}")

    # 5. Flags (we flag, we do not delete).
    df["is_boilerplate"] = df["text_norm"].str.contains(BOILERPLATE_PATTERN)
    df["is_synthetic"] = df["text"].str.contains(SYNTHETIC_PATTERN)

    out_cols = [
        "category", "sub_category", "text", "text_norm", "n_words", "source",
        "dup_count", "is_null_sub", "is_boilerplate", "is_synthetic",
    ]
    df = df[out_cols].sort_values(["category", "sub_category"]).reset_index(drop=True)
    df.insert(0, "id", range(len(df)))

    out_csv = raw_dir / "clean.csv"
    df.to_csv(out_csv, index=False)

    # 6. Report.
    log.append("")
    log.append(f"categories                            : {df['category'].nunique()}")
    log.append(f"sub-categories                        : {df['sub_category'].nunique()}")
    log.append(f"boilerplate rows                      : {df['is_boilerplate'].sum():,} "
               f"({df['is_boilerplate'].mean():.1%})")
    log.append(f"synthetic rows (train-only)           : {df['is_synthetic'].sum():,}")
    log.append(f"null sub_category filled              : {df['is_null_sub'].sum():,}")
    log.append(f"median words / p90                    : {df['n_words'].median():.0f} / "
               f"{df['n_words'].quantile(0.9):.0f}")

    cat_counts = df["category"].value_counts()
    log.append(f"imbalance (largest / smallest cat)    : "
               f"{cat_counts.iloc[0]:,} / {cat_counts.iloc[-1]:,}")
    log.append("")
    log.append("=== rows per category ===")
    log.append(cat_counts.to_string())
    log.append("")
    log.append("=== rows per (category, sub_category) ===")
    log.append(df.groupby(["category", "sub_category"]).size()
               .sort_values(ascending=False).to_string())

    report = "\n".join(log)
    (raw_dir / "clean_report.txt").write_text(report, encoding="utf-8")
    print(report)
    print(f"\nwrote {out_csv} and {raw_dir / 'clean_report.txt'}")


if __name__ == "__main__":
    main()
