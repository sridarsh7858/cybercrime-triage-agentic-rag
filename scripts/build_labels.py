"""Step 2 of C1: final labels + near-duplicate groups for the I4C data.

Reads  data/i4c_cyberguard/clean.csv          (output of clean_i4c.py)
Writes data/i4c_cyberguard/labeled.csv        (adds label_cat, label_sub, pool, group_id)
       data/i4c_cyberguard/labels_report.txt

What it fixes:
  1. Tiny classes        -> merged/remapped via i4c_taxonomy.REAL_MAP; fails if
                            any real class is still below MIN_CLASS_SIZE.
  2. Synthetic overlap   -> synthetic rows go to pool="excluded" (their labels
                            are random w.r.t. their text); only pool="eval"
                            rows are used for train/val/test.
  3. Near-duplicates     -> exact dedupe left variants of the same complaint
                            (one spam text was filed ~3,400 times with small
                            edits). MinHash groups them into group_id so the
                            split (step 3) keeps every group on one side.
  4. Catch-all "Other"   -> kept as other_cyber_crime; flagged via
                            CATCH_ALL_CATS so metrics are reported with and
                            without it.

Run:  .venv/Scripts/python scripts/build_labels.py [--threshold 0.7]
"""

from __future__ import annotations

import argparse
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from i4c_taxonomy import (  # noqa: E402
    CATCH_ALL_CATS, MIN_CLASS_SIZE, REAL_MAP, cat_of,
)

DATA_DIR = Path("data/i4c_cyberguard")

# MinHash settings: 64 hash functions split into 16 bands of 4 rows.
# Two texts land in the same bucket of some band with high probability when
# their shingle Jaccard is above ~0.5; candidates are then verified against
# the --threshold (estimated Jaccard of word 3-gram shingles).
NUM_PERM = 64
BANDS = 16
ROWS = NUM_PERM // BANDS
SHINGLE = 3
PRIME = (1 << 31) - 1  # keeps a*x below 2**62, so uint64 never overflows
SEED = 42


# --------------------------------------------------------------------------- #
# Near-duplicate grouping
# --------------------------------------------------------------------------- #
def shingles(text: str) -> np.ndarray:
    words = text.split()
    grams = {" ".join(words[i:i + SHINGLE]) for i in range(max(1, len(words) - SHINGLE + 1))}
    # crc32 is stable across runs (Python's hash() is randomised per process).
    return np.fromiter((zlib.crc32(g.encode()) & 0x7FFFFFFF for g in grams), dtype=np.uint64)


def minhash_signatures(texts: pd.Series) -> np.ndarray:
    rng = np.random.default_rng(SEED)
    a = rng.integers(1, PRIME, size=NUM_PERM, dtype=np.uint64)[:, None]
    b = rng.integers(0, PRIME, size=NUM_PERM, dtype=np.uint64)[:, None]
    sig = np.empty((len(texts), NUM_PERM), dtype=np.uint64)
    for i, text in enumerate(texts):
        x = shingles(text)[None, :]
        sig[i] = ((a * x + b) % PRIME).min(axis=1)
    return sig


class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = np.arange(n)

    def find(self, i: int) -> int:
        root = i
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[i] != root:  # path compression
            self.parent[i], i = root, self.parent[i]
        return root

    def union(self, i: int, j: int) -> None:
        ri, rj = self.find(i), self.find(j)
        if ri != rj:
            self.parent[max(ri, rj)] = min(ri, rj)


def near_duplicate_groups(texts: pd.Series, threshold: float) -> np.ndarray:
    sig = minhash_signatures(texts)
    uf = UnionFind(len(texts))
    for band in range(BANDS):
        block = np.ascontiguousarray(sig[:, band * ROWS:(band + 1) * ROWS])
        keys = block.view(np.dtype((np.void, block.dtype.itemsize * ROWS))).ravel()
        _, inverse, counts = np.unique(keys, return_inverse=True, return_counts=True)
        if (counts > 1).sum() == 0:
            continue
        order = np.argsort(inverse, kind="stable")
        starts = np.concatenate(([0], np.cumsum(counts)[:-1]))
        for bucket in np.flatnonzero(counts > 1):
            members = order[starts[bucket]:starts[bucket] + counts[bucket]]
            rep = members[0]
            # Compare every member with the bucket's first member (O(m), not O(m^2)).
            sim = (sig[members[1:]] == sig[rep]).mean(axis=1)
            for m in members[1:][sim >= threshold]:
                uf.union(int(rep), int(m))
    roots = np.array([uf.find(i) for i in range(len(texts))])
    # Re-number groups 0..G-1 in order of first appearance.
    _, group_id = np.unique(roots, return_inverse=True)
    return group_id


# --------------------------------------------------------------------------- #
# Labels
# --------------------------------------------------------------------------- #
def assign_labels(df: pd.DataFrame) -> pd.DataFrame:
    real = ~df["is_synthetic"]
    real_keys = list(zip(df.loc[real, "category"], df.loc[real, "sub_category"]))
    missing = sorted(set(k for k in real_keys if k not in REAL_MAP))
    if missing:
        raise SystemExit(f"Unmapped real (category, sub_category) pairs: {missing}")

    df = df.copy()
    df["label_sub"] = None
    df.loc[real, "label_sub"] = [REAL_MAP[k] for k in real_keys]
    # Synthetic rows keep no label: their labels are noise (see i4c_taxonomy.py).
    df["pool"] = np.where(real, "eval", "excluded")
    df["label_cat"] = df["label_sub"].map(lambda s: cat_of(s) if isinstance(s, str) else None)
    df["is_catch_all"] = df["label_cat"].isin(CATCH_ALL_CATS)
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--threshold", type=float, default=0.7,
                        help="min estimated Jaccard (word 3-grams) to call two texts near-duplicates")
    args = parser.parse_args()

    df = pd.read_csv(args.data_dir / "clean.csv", dtype={"text": str, "text_norm": str})
    log: list[str] = [f"input clean.csv: {len(df):,} rows", ""]

    # --- labels (issues 1, 2, 4) ---
    df = assign_labels(df)
    log.append("=== pools ===")
    log.append(df["pool"].value_counts().to_string())

    eval_rows = df[df["pool"] == "eval"]
    sub_counts = eval_rows["label_sub"].value_counts()
    too_small = sub_counts[sub_counts < MIN_CLASS_SIZE]
    if not too_small.empty:
        raise SystemExit(f"Real classes below MIN_CLASS_SIZE={MIN_CLASS_SIZE}:\n{too_small}")

    # --- near-duplicate groups (issue 3) ---
    df["group_id"] = near_duplicate_groups(df["text_norm"], args.threshold)
    df["group_size"] = df.groupby("group_id")["id"].transform("size")

    groups = df.groupby("group_id")
    multi = df[df["group_size"] > 1]
    mixed_label = groups["label_sub"].nunique(dropna=False) > 1
    mixed_pool = groups["pool"].nunique() > 1
    log.append("")
    log.append(f"=== near-duplicate groups (threshold {args.threshold}) ===")
    log.append(f"groups                               : {df['group_id'].nunique():,}")
    log.append(f"rows in a group of size > 1          : {len(multi):,} ({len(multi) / len(df):.1%})")
    log.append(f"groups of size > 1                   : {multi['group_id'].nunique():,}")
    log.append(f"groups with >1 label_sub             : {mixed_label.sum():,} "
               f"({df['group_id'].isin(mixed_label[mixed_label].index).sum():,} rows)")
    log.append(f"groups mixing real + synthetic       : {mixed_pool.sum():,}")
    log.append("")
    log.append("largest groups:")
    top = groups.agg(size=("id", "size"), labels=("label_sub", lambda s: s.value_counts().to_dict()),
                     example=("text_norm", lambda s: s.iloc[0][:110]))
    for gid, row in top.sort_values("size", ascending=False).head(10).iterrows():
        log.append(f"  g{gid:<6} n={row['size']:<5} {row['labels']}")
        log.append(f"           {row['example']}...")

    # --- class tables ---
    eval_rows = df[df["pool"] == "eval"]

    def table(level: str) -> pd.DataFrame:
        return pd.DataFrame({
            "rows": eval_rows[level].value_counts(),
            "groups": eval_rows.groupby(level)["group_id"].nunique(),
            "boilerplate": eval_rows.groupby(level)["is_boilerplate"].sum(),
        }).fillna(0).astype(int).sort_values("rows", ascending=False)

    cat_t, sub_t = table("label_cat"), table("label_sub")
    log.append("")
    log.append(f"=== eval pool: {len(cat_t)} categories, {len(sub_t)} sub-categories ===")
    log.append(f"category imbalance (largest/smallest): {cat_t['rows'].iloc[0]:,} / {cat_t['rows'].iloc[-1]:,}")
    log.append(f"catch-all ({', '.join(sorted(CATCH_ALL_CATS))}) rows: {eval_rows['is_catch_all'].sum():,}")
    log.append("('groups' = rows after collapsing near-duplicates; 'boilerplate' = bank 'hold reverse' template rows)")
    log.append("")
    log.append(cat_t.to_string())
    log.append("")
    log.append(sub_t.to_string())

    out_cols = [
        "id", "label_cat", "label_sub", "pool", "group_id", "group_size", "is_catch_all",
        "is_boilerplate", "is_synthetic", "n_words", "source", "category", "sub_category",
        "text", "text_norm",
    ]
    out_csv = args.data_dir / "labeled.csv"
    df[out_cols].to_csv(out_csv, index=False)

    report = "\n".join(log)
    (args.data_dir / "labels_report.txt").write_text(report, encoding="utf-8")
    print(report)
    print(f"\nwrote {out_csv} and {args.data_dir / 'labels_report.txt'}")


if __name__ == "__main__":
    main()
