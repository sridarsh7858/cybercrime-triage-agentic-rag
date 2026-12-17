"""C6: hybrid retrieval of similar PAST complaints (TRAIN rows only).

    query ──► BM25 top-20 ──┐
          └─► vector top-20 ┴─► RRF fusion ─► cross-encoder rerank ─► top-4 Hits

Why two retrievers:
  * BM25 (sparse, exact words) is strong on the portal's fixed vocabulary:
    "upi", "otp", "hold reverse", bank and app names, Hinglish spellings.
  * Vectors (nomic-embed-text) match meaning across paraphrases and spellings
    ("paise kat gaye" ~ "amount debited").
  * Reciprocal Rank Fusion merges the two ranked lists without having to make
    their scores comparable: score(d) = sum over lists of 1 / (60 + rank_d).
  * A cross-encoder then reads (query, candidate) pairs TOGETHER, which is more
    accurate than comparing two separately made vectors, but too slow to run on
    70k rows, so it only re-orders the ~30 fused candidates.

What the hits are used for (app/pipeline/graph.py):
  * their labels widen the classifier's shortlist and are shown to the LLM as
    few-shot examples,
  * knn_vote() gives a second opinion label,
  * the officer sees "similar past cases".
Playbook steps are NOT retrieved: they come from a deterministic label lookup.

`mode` exists for the ablation (scripts/eval_retrieval.py):
bm25 | vector | hybrid | hybrid_rerank.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from app import config
from app.services.shortlist import normalise_for_tfidf

Mode = Literal["bm25", "vector", "hybrid", "hybrid_rerank"]
MODES: tuple[str, ...] = ("bm25", "vector", "hybrid", "hybrid_rerank")
RRF_K = 60

# Very common English + Hinglish function words: they carry no crime signal and
# make BM25 match on filler. Kept short on purpose.
STOPWORDS = frozenset("""
a an and are as at be been by for from has have he her him his i in is it its me my of on or our
she so that the their them they this to was we were which with you your will would can could
had did do does not no yes also then than there here what when who all any into about after
ki ka ke ko hai hain tha thi the se me mai main mera meri mere ne bhi aur ye yeh wo woh kya
""".split())


def tokenize(text: str) -> list[str]:
    """Same normalisation as the TF-IDF model (lowercase, no digits/punct), minus stopwords."""
    return [t for t in normalise_for_tfidf(text).split() if t not in STOPWORDS and len(t) > 1]


def doc_prefix(text: str) -> str:
    return "search_document: " + text  # nomic-embed-text task prefixes


def query_prefix(text: str) -> str:
    return "search_query: " + text


# --------------------------------------------------------------------------- #
# Pure helpers (unit tested)
# --------------------------------------------------------------------------- #
def rrf(rank_lists: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion. Each list is doc ids, best first. Returns (id, score), best first."""
    scores: dict[str, float] = {}
    for ranks in rank_lists:
        for r, doc_id in enumerate(ranks, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + r)
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))


def knn_vote(hits: list["Hit"]) -> str | None:
    """Most common label among the hits; ties go to the better-ranked hit."""
    if not hits:
        return None
    counts = Counter(h.label for h in hits)
    best = max(counts.values())
    for h in hits:  # first (best-ranked) label with the top count
        if counts[h.label] == best:
            return h.label
    return None


@dataclass
class Hit:
    id: str
    text: str
    label: str
    bm25_rank: int | None = None
    vec_rank: int | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Retriever
# --------------------------------------------------------------------------- #
class HybridRetriever:
    """Loads the index written by scripts/build_index.py. Heavy parts load lazily."""

    def __init__(self, index_dir: str | Path | None = None, *, embed=None, reranker=None):
        self.dir = Path(index_dir or config.INDEX_DIR)
        docs = json.loads((self.dir / "docs.json").read_text(encoding="utf-8"))
        self.ids: list[str] = docs["ids"]
        self.texts: dict[str, str] = dict(zip(docs["ids"], docs["texts"]))
        self.labels: dict[str, str] = dict(zip(docs["ids"], docs["labels"]))
        self._bm25 = None
        self._collection = None
        self._embed = embed          # injectable for tests: list[str] -> list[list[float]]
        self._reranker = reranker    # injectable for tests: (query, [docs]) -> [scores]

    # ---- lazy loaders ----
    @property
    def bm25(self):
        if self._bm25 is None:
            import bm25s
            self._bm25 = bm25s.BM25.load(str(self.dir / "bm25"))
        return self._bm25

    @property
    def collection(self):
        if self._collection is None:
            import chromadb
            client = chromadb.PersistentClient(path=str(self.dir / "chroma"))
            self._collection = client.get_collection("i4c_train")
        return self._collection

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._embed is None:
            self._embed = ollama_embedder()
        return self._embed(texts)

    def rerank_scores(self, query: str, docs: list[str]) -> list[float]:
        if self._reranker is None:
            from app.services.rerank import CrossEncoderReranker
            self._reranker = CrossEncoderReranker()
        return self._reranker(query, docs)

    # ---- the two retrievers ----
    def bm25_search(self, text: str, n: int) -> list[str]:
        vocab = self.bm25.vocab_dict
        q = [t for t in tokenize(text) if t in vocab]
        if not q:
            return []
        idx, _scores = self.bm25.retrieve([q], k=n, show_progress=False)
        return [self.ids[i] for i in idx[0]]

    def vector_search(self, text: str, n: int) -> list[str]:
        vec = self.embed([query_prefix(text)])[0]
        res = self.collection.query(query_embeddings=[vec], n_results=n, include=[])
        return list(res["ids"][0])

    # ---- public ----
    def search(self, text: str, k: int | None = None, mode: Mode | None = None,
               pool: int | None = None) -> list[Hit]:
        k = k or config.RETRIEVE_K
        mode = mode or config.RETRIEVE_MODE
        pool = pool or config.RETRIEVE_POOL
        if mode not in MODES:
            raise ValueError(f"unknown retrieval mode {mode!r}")

        bm = self.bm25_search(text, pool) if mode != "vector" else []
        ve = self.vector_search(text, pool) if mode != "bm25" else []
        bm_rank = {d: r for r, d in enumerate(bm, 1)}
        ve_rank = {d: r for r, d in enumerate(ve, 1)}

        if mode == "bm25":
            fused = [(d, None) for d in bm]
        elif mode == "vector":
            fused = [(d, None) for d in ve]
        else:
            fused = rrf([bm, ve])

        hits = [Hit(d, self.texts[d], self.labels[d], bm_rank.get(d), ve_rank.get(d), s)
                for d, s in fused]
        if mode == "hybrid_rerank" and hits:
            scores = self.rerank_scores(text, [h.text for h in hits])
            for h, s in zip(hits, scores):
                h.rerank_score = float(s)
            hits.sort(key=lambda h: -h.rerank_score)
        return hits[:k]


def ollama_embedder(model: str | None = None):
    """Batch embedder through the local Ollama server."""
    import ollama
    client = ollama.Client(host=config.OLLAMA_HOST)
    name = model or config.EMBED_MODEL

    def embed(texts: list[str]) -> list[list[float]]:
        return [list(v) for v in client.embed(model=name, input=texts, truncate=False).embeddings]
    return embed


_default: HybridRetriever | None = None


def default() -> HybridRetriever:
    global _default
    if _default is None:
        _default = HybridRetriever()
    return _default


def short(text: str, n: int = 40) -> str:
    """First n words, for display."""
    words = re.sub(r"\s+", " ", text).strip().split()
    return " ".join(words[:n]) + (" ..." if len(words) > n else "")
