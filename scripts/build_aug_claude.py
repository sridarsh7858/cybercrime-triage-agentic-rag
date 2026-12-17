"""Build augmented/aug_rows_claude.csv from the paraphrases written by Claude (augmented/claude/out_*.tsv).

Each tsv line = source row id <TAB> style (en | hi = Hinglish) <TAB> paraphrase. The paraphrases were
written by Claude (Opus) from label-consistent TRAIN complaints of 10 small classes (sources listed in
augmented/claude/src_*.txt). Rules used when writing: keep the facts, add nothing new, drop names,
emails and digits, neutral wording for hate-speech and sextortion cases, never sexual-content classes.
Off-label sources (e.g. sextortion filed as ransomware) were skipped by hand.

Checks here: source must be a TRAIN, non-synthetic row; the label and group_id are copied from it;
text cleaned like the real data (clean_i4c.normalise + digits removed); dropped if < 5 words,
duplicate, or Jaccard >= 0.9 with its source (near copy). The earlier Llama rows (aug_rows.csv) are
left untouched. Training uses this file with: finetune.py --aug --aug-file aug_rows_claude.csv
Run: PYTHONPATH=scripts uv run python scripts/build_aug_claude.py
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from clean_i4c import normalise

D = Path("data/i4c_cyberguard")
OUT = D / "augmented"
AUG_ID_BASE = 20_000_000


def clean(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\d+", " ", normalise(t))).strip()


def jaccard(a: str, b: str) -> float:
    x, y = set(a.split()), set(b.split())
    return len(x & y) / max(1, len(x | y))


def main() -> None:
    rows = []
    for f in sorted((OUT / "claude").glob("out_*.tsv")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                sid, style, text = line.split("\t", 2)
                rows.append({"src_id": int(sid), "style": style, "raw": text})
    a = pd.DataFrame(rows)
    lab = pd.read_csv(D / "labeled.csv", dtype={"text_norm": str}).merge(pd.read_csv(D / "split.csv"), on="id")
    src = lab.set_index("id")
    ok_src = a["src_id"].map(lambda i: i in src.index and src.at[i, "split"] == "train"
                             and not src.at[i, "is_synthetic"])
    stats = {"written": len(a), "bad_source": int((~ok_src).sum())}
    a = a[ok_src].copy()
    a["text_norm"] = a["raw"].map(clean)
    a["n_words"] = a["text_norm"].str.split().str.len()
    short = a["n_words"] < 5
    a["jac"] = [jaccard(t, str(src.at[s, "text_norm"])) for s, t in zip(a["src_id"], a["text_norm"])]
    near = a["jac"] >= 0.9
    dup = a.duplicated("text_norm")
    stats.update(short=int(short.sum()), near_copy=int(near.sum()), duplicate=int((dup & ~short & ~near).sum()))
    a = a[~short & ~near & ~dup].reset_index(drop=True)
    for c in ["label_cat", "label_sub", "group_id", "is_catch_all"]:
        a[c] = a["src_id"].map(src[c])
    out = pd.DataFrame({
        "id": AUG_ID_BASE + a.index, "src_id": a["src_id"], "aug_method": "claude_" + a["style"],
        "label_cat": a["label_cat"], "label_sub": a["label_sub"], "group_id": a["group_id"],
        "text": a["text_norm"], "text_norm": a["text_norm"], "n_words": a["n_words"],
        "is_catch_all": a["is_catch_all"], "is_boilerplate": False, "is_synthetic": False, "is_augmented": True})
    out.to_csv(OUT / "aug_rows_claude.csv", index=False)
    lines = [f"Claude-written augmentation: {stats}", f"kept {len(out)} rows, mean Jaccard to source "
             f"{a['jac'].mean():.2f}, styles {out['aug_method'].value_counts().to_dict()}", "",
             "rows per class (train originals + augmented):"]
    tr = lab[(lab["split"] == "train") & ~lab["is_synthetic"]]["label_sub"].value_counts()
    for lbl, n in out["label_sub"].value_counts().items():
        lines.append(f"  {lbl:42s} {tr.get(lbl, 0):5d} + {n:4d}  (from {a[a.label_sub == lbl].src_id.nunique()} sources)")
    (OUT / "report_claude.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
