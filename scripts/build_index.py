"""C6 step 1: build the retrieval index from TRAIN rows only.

    uv run python scripts/build_index.py              # build (resumes embeddings)
    uv run python scripts/build_index.py --limit 2000 # quick smoke build

Writes to data/i4c_cyberguard/index/ (config.INDEX_DIR):
  docs.json      ids, texts, labels (row order = BM25 doc index)
  bm25/          bm25s index
  chroma/        Chroma collection "i4c_train" (cosine, nomic-embed-text)
  manifest.json  counts + settings, for the paper

Rules:
  * split == "train" only (val/test never enter the index: checked below)
  * at most MAX_PER_GROUP rows per template group, so near-identical
    "PLEASE HOLD REVERSE" bank texts cannot fill every top-4
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config  # noqa: E402
from app.services.retrieve import doc_prefix, ollama_embedder, tokenize  # noqa: E402

DATA = Path("data/i4c_cyberguard")
MAX_PER_GROUP = 3
BATCH = 64
EMBED_CHARS = 1500  # long outliers trimmed before embedding


def load_train() -> pd.DataFrame:
    lab = pd.read_csv(DATA / "labeled.csv")
    split = pd.read_csv(DATA / "split.csv")
    d = lab.merge(split, on="id")
    t = d[(d["split"] == "train") & (~d["is_synthetic"].astype(bool))].copy()
    t = t.sort_values("id").groupby("group_id", sort=False).head(MAX_PER_GROUP)
    held_out = set(d.loc[d["split"] != "train", "id"])
    assert not (set(t["id"]) & held_out), "val/test rows leaked into the index"
    t["text"] = t["text"].astype(str)
    return t.reset_index(drop=True)


def build_bm25(texts: list[str], out: Path) -> None:
    import bm25s
    retriever = bm25s.BM25()
    retriever.index([tokenize(t) or ["_empty_"] for t in texts], show_progress=True)
    retriever.save(str(out))


def embed_with_retry(embed, batch: list[str], tries: int = 4) -> list[list[float]]:
    """The local Ollama runner occasionally drops a request; retry, then split the batch."""
    for attempt in range(tries):
        try:
            return embed(batch)
        except Exception as e:  # noqa: BLE001
            print(f"  embed error (try {attempt + 1}): {str(e)[:120]}", flush=True)
            time.sleep(3 * (attempt + 1))
    if len(batch) == 1:
        raise RuntimeError("embedding failed for a single text")
    mid = len(batch) // 2
    return embed_with_retry(embed, batch[:mid]) + embed_with_retry(embed, batch[mid:])


def build_chroma(ids: list[str], texts: list[str], labels: list[str], cats: list[str],
                 out: Path) -> int:
    import chromadb
    client = chromadb.PersistentClient(path=str(out))
    col = client.get_or_create_collection("i4c_train", metadata={"hnsw:space": "cosine"})
    have = set(col.get(include=[])["ids"]) if col.count() else set()
    todo = [i for i, d in enumerate(ids) if d not in have]
    print(f"chroma: {len(have)} already embedded, {len(todo)} to go")
    embed = ollama_embedder()
    t0 = time.time()
    for b in range(0, len(todo), BATCH):
        chunk = todo[b:b + BATCH]
        vecs = embed_with_retry(embed, [doc_prefix(texts[i][:EMBED_CHARS]) for i in chunk])
        col.add(ids=[ids[i] for i in chunk], embeddings=vecs,
                metadatas=[{"label_sub": labels[i], "label_cat": cats[i]} for i in chunk])
        done = b + len(chunk)
        if (b // BATCH) % 20 == 0 or done == len(todo):
            rate = done / max(time.time() - t0, 1e-6)
            print(f"  {done}/{len(todo)}  {rate:.0f} docs/s  eta {(len(todo) - done) / rate / 60:.1f} min",
                  flush=True)
    return col.count()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="only the first N rows (smoke test)")
    ap.add_argument("--skip-vectors", action="store_true")
    args = ap.parse_args()

    out = Path(config.INDEX_DIR)
    out.mkdir(parents=True, exist_ok=True)
    t = load_train()
    if args.limit:
        t = t.head(args.limit)
    ids = t["id"].astype(str).tolist()
    texts = t["text"].tolist()
    labels = t["label_sub"].tolist()
    cats = t["label_cat"].tolist()
    print(f"train rows in index: {len(t)} (max {MAX_PER_GROUP} per template group)")

    (out / "docs.json").write_text(json.dumps({"ids": ids, "texts": texts, "labels": labels},
                                              ensure_ascii=False), encoding="utf-8")
    build_bm25(texts, out / "bm25")
    n_vec = 0 if args.skip_vectors else build_chroma(ids, texts, labels, cats, out / "chroma")

    manifest = {
        "built_on": date.today().isoformat(), "rows": len(t), "vectors": n_vec,
        "source": "labeled.csv x split.csv, split=train, not synthetic",
        "max_per_group": MAX_PER_GROUP, "embed_model": config.EMBED_MODEL,
        "embed_prefix": "search_document: / search_query:", "bm25": "bm25s, tokenize() in retrieve.py",
        "labels": t["label_sub"].value_counts().to_dict(),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k != "labels"}, indent=2))


if __name__ == "__main__":
    main()
