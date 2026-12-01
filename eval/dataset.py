"""Builds eval/testset.jsonl — the frozen bench every reported number comes from.

Four subsets, each measuring something different:

  heldout       stratified sample of real corpus complaints. Carries the
                corpus's own `sub_category` / `primary_category` labels, so
                classification and retrieval accuracy need no hand annotation.
  ocr           authored screenshot cases (eval/probes.py). Exercises Node A.
  adversarial   authored negation / timeline cases. Exercises Node D.
  non_incident  greetings and small talk. Exercises Node B.

LEAKAGE. Held-out complaints are still inside the ChromaDB index — re-indexing
300,999 documents minus a sample is not practical on the target hardware. The
harness therefore excludes the complaint from its own retrieval by
`complaint_id` at query time (see eval/variants.py). This is exact, because
`complaint_id` is unique across all 300,999 rows. Near-duplicates of a held-out
complaint may still be retrieved; the paper reports this as a stated limitation
rather than claiming a fully disjoint index.

Usage:
    python -m eval.dataset --per-sub 10 --seed 20260802
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sqlite3
from collections import defaultdict

from app.core.config import settings
from eval import probes
from eval.taxonomy import SUB_TO_PRIMARY

_DB = os.path.join(settings.CHROMA_DB_DIR, "chroma.sqlite3")
_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "testset.jsonl")

# Metadata carried through to the gold record. `complaint_id` is load-bearing
# (self-exclusion); the rest are secondary label sets the paper can score.
_WANTED_KEYS = (
    "complaint_id",
    "chroma:document",
    "primary_category",
    "sub_category",
    "severity_level",
    "routing_department",
    "platform",
    "jurisdiction",
    "amount_lost",
)

# The ingest script prefixed every document with this. It is an artefact of the
# corpus format, not part of the citizen's complaint, so it is stripped before
# the text is used as a query.
_DOC_PREFIX = "complaint_text:"


def _strip_prefix(document: str) -> str:
    text = (document or "").strip()
    if text.lower().startswith(_DOC_PREFIX):
        text = text[len(_DOC_PREFIX):]
    return text.strip()


def _stratified_ids(conn: sqlite3.Connection, per_sub: int, rng: random.Random) -> list[int]:
    """Sample `per_sub` rows from each of the 28 sub-categories."""
    by_sub: dict[str, list[int]] = defaultdict(list)
    for row_id, sub in conn.execute(
        "select id, string_value from embedding_metadata where key='sub_category'"
    ):
        if sub:
            by_sub[sub].append(row_id)

    missing = set(SUB_TO_PRIMARY) - set(by_sub)
    if missing:
        raise RuntimeError(f"taxonomy lists sub-categories absent from the corpus: {sorted(missing)}")

    chosen: list[int] = []
    for sub in sorted(by_sub):
        pool = by_sub[sub]
        if len(pool) < per_sub:
            raise RuntimeError(f"sub-category {sub!r} has only {len(pool)} rows, need {per_sub}")
        chosen.extend(rng.sample(pool, per_sub))
    return chosen


def _fetch_metadata(conn: sqlite3.Connection, ids: list[int]) -> dict[int, dict]:
    """Pull the wanted metadata keys for the sampled rows."""
    out: dict[int, dict] = defaultdict(dict)
    id_list = ",".join(str(i) for i in ids)
    key_list = ",".join("?" for _ in _WANTED_KEYS)
    query = (
        f"select id, key, string_value from embedding_metadata "
        f"where id in ({id_list}) and key in ({key_list})"
    )
    for row_id, key, value in conn.execute(query, _WANTED_KEYS):
        out[row_id][key] = value
    return out


def build_heldout(per_sub: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    conn = sqlite3.connect(_DB)
    try:
        ids = _stratified_ids(conn, per_sub, rng)
        meta = _fetch_metadata(conn, ids)
    finally:
        conn.close()

    records = []
    for n, row_id in enumerate(sorted(ids), start=1):
        m = meta.get(row_id, {})
        text = _strip_prefix(m.get("chroma:document", ""))
        if not text:
            continue
        sub = m.get("sub_category")
        records.append(
            {
                "id": f"HELD-{n:04d}",
                "subset": "heldout",
                "raw_query": text,
                "raw_ocr_text": "",
                "gold_is_threat": True,
                "gold_complaint_id": m.get("complaint_id"),
                "gold_sub_category": sub,
                "gold_primary_category": m.get("primary_category") or SUB_TO_PRIMARY.get(sub),
                "gold_severity": m.get("severity_level"),
                "gold_routing_department": m.get("routing_department"),
                "gold_platform": m.get("platform"),
                "gold_jurisdiction": m.get("jurisdiction"),
            }
        )
    return records


def build_probes() -> list[dict]:
    records = []

    for n, probe in enumerate(probes.NON_INCIDENTS, start=1):
        records.append(
            {
                "id": f"NON-{n:04d}",
                "subset": "non_incident",
                "raw_query": probe["raw_query"],
                "raw_ocr_text": "",
                "gold_is_threat": False,
                "gold_complaint_id": None,
                "gold_sub_category": None,
                "gold_primary_category": None,
            }
        )

    for n, probe in enumerate(probes.OCR_PROBES, start=1):
        sub = probe["gold_sub_category"]
        records.append(
            {
                "id": f"OCR-{n:04d}",
                "subset": "ocr",
                "raw_query": probe["raw_query"],
                "raw_ocr_text": probe["raw_ocr_text"],
                "gold_is_threat": True,
                "gold_complaint_id": None,
                "gold_sub_category": sub,
                "gold_primary_category": SUB_TO_PRIMARY[sub],
                "forbidden_terms": probe["forbidden_terms"],
            }
        )

    for n, probe in enumerate(probes.ADVERSARIAL_PROBES, start=1):
        sub = probe["gold_sub_category"]
        records.append(
            {
                "id": f"ADV-{n:04d}",
                "subset": "adversarial",
                "raw_query": probe["raw_query"],
                "raw_ocr_text": "",
                "gold_is_threat": True,
                "gold_complaint_id": None,
                "gold_sub_category": sub,
                "gold_primary_category": SUB_TO_PRIMARY[sub],
                "negation_probe": probe["negation_probe"],
            }
        )

    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the frozen evaluation bench.")
    parser.add_argument("--per-sub", type=int, default=10,
                        help="held-out complaints sampled per sub-category (28 sub-categories)")
    parser.add_argument("--seed", type=int, default=20260802,
                        help="sampling seed; report this in the paper")
    parser.add_argument("--out", default=_OUT)
    args = parser.parse_args()

    records = build_heldout(args.per_sub, args.seed) + build_probes()

    with open(args.out, "w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    counts: dict[str, int] = defaultdict(int)
    for record in records:
        counts[record["subset"]] += 1

    print(f"wrote {len(records)} cases -> {args.out}")
    for subset in sorted(counts):
        print(f"  {subset:<14} {counts[subset]:>4}")
    print(f"  seed={args.seed} per_sub={args.per_sub}")


if __name__ == "__main__":
    main()
