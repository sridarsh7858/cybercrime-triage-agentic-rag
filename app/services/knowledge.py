"""Knowledge base for RAG generation: official documents + playbook steps.

Two collections, both searched with the same hybrid retrieval as C6
(BM25 + nomic vectors, fused with RRF):

    official_docs    chunks (~200 words) of the official documents in knowledge/raw/,
                     built by scripts/build_knowledge.py -> knowledge/chunks.jsonl.
                     Each chunk keeps its source key, page and audience.
    playbook_steps   the 79 checked steps in app/data/playbooks/ (one passage each).

Every passage carries what a citation needs (source key, authority, title, url,
pinpoint), so an answer generated from passages can cite each sentence.

Audience filter: a citizen only gets passages marked audience "all" (documents)
or "citizen" (steps); the cyber cell gets everything. MITRE ATT&CK, CERT-In
directions, evidence law etc. are cyber-cell only (see knowledge/manifest.json).

If the vector index is missing or Ollama is down, search falls back to BM25 only
(the reason is kept in `vector_error`), so the app keeps answering.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from app import config, taxonomy
from app.services import playbooks as pb_mod
from app.services.retrieve import STOPWORDS, doc_prefix, ollama_embedder, query_prefix, rrf

Collection = Literal["docs", "steps"]
Audience = Literal["citizen", "cyber_cell"]
CHROMA_NAMES = {"docs": "official_docs", "steps": "playbook_steps"}


def tokenize(text: str) -> list[str]:
    """Lowercase words, KEEPING digits: "1930", "66c", "3(2)(b)" matter here."""
    words = re.sub(r"[^\w\s]", " ", text.lower()).split()
    return [w for w in words if w not in STOPWORDS and len(w) > 1]


# --------------------------------------------------------------------------- #
# Passages
# --------------------------------------------------------------------------- #
@dataclass
class Passage:
    id: str                      # "rbi_liability_2017#004" or a step id "CIT-FIN-01"
    kind: str                    # doc | step
    text: str
    source: str                  # key in sources.json
    authority: str
    title: str
    url: str
    cite: str                    # pinpoint: "p. 4" / step's para or rule
    audience: str                # docs: all | cyber_cell ; steps: citizen | cyber_cell
    labels: list[str] = field(default_factory=list)   # steps only: label patterns
    phase: str | None = None                           # steps only
    bm25_rank: int | None = None
    vec_rank: int | None = None
    score: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    def visible_to(self, audience: Audience) -> bool:
        if audience == "cyber_cell":
            return True
        return self.audience in ("all", "citizen")


# --------------------------------------------------------------------------- #
# Chunking (pure; used by scripts/build_knowledge.py, unit tested)
# --------------------------------------------------------------------------- #
# A sentence ends at . ! ? ; followed by a capital letter (not a digit: "Rs. 500").
_SENT_END = re.compile(r"(?<=[.!?;])\s+(?=[\"'(\[“‘]?[A-Z])")


def split_sentences(paragraph: str) -> list[str]:
    paragraph = re.sub(r"\s+", " ", paragraph).strip()
    return [s.strip() for s in _SENT_END.split(paragraph) if s.strip()] if paragraph else []


def chunk_units(units: list[tuple[int | None, str]], *, target: int = 180,
                max_words: int = 300, overlap: int = 1) -> list[dict]:
    """Pack (page, sentence) units into chunks of ~target words.

    A chunk closes once it reaches `target` words; a sentence longer than
    `max_words` is cut into word windows. The last `overlap` sentence(s) of a chunk
    start the next one (only if short), so a fact on a boundary is not lost.
    Returns [{"page": first page, "text": ..., "words": n}].
    """
    pieces: list[tuple[int | None, str]] = []
    for page, sent in units:
        w = sent.split()
        if len(w) <= max_words:
            pieces.append((page, sent))
        else:
            for i in range(0, len(w), max_words):
                pieces.append((page, " ".join(w[i:i + max_words])))

    chunks: list[dict] = []
    cur: list[tuple[int | None, str]] = []
    carried = 0  # how many units at the start of `cur` were copied from the previous chunk

    def words(units) -> int:
        return sum(len(s.split()) for _, s in units)

    def close():
        nonlocal cur, carried
        if len(cur) > carried:  # never emit a chunk made only of the overlap
            chunks.append({"page": cur[carried][0] if carried < len(cur) else cur[0][0],
                           "text": " ".join(s for _, s in cur), "words": words(cur)})
        keep = [u for u in cur[-overlap:] if len(u[1].split()) <= 60] if overlap else []
        cur, carried = list(keep), len(keep)

    for page, sent in pieces:
        k = len(sent.split())
        if cur and words(cur) + k > max_words:
            if len(cur) > carried:
                close()
            if words(cur) + k > max_words:  # the overlap itself would overflow: drop it
                cur, carried = [], 0
        cur.append((page, sent))
        if words(cur) >= target:
            close()
    if len(cur) > carried:
        close()
    return chunks


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def load_doc_passages(chunks_file: str | Path | None = None) -> list[Passage]:
    path = Path(chunks_file or Path(config.KNOWLEDGE_DIR) / "chunks.jsonl")
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            out.append(Passage(id=d["id"], kind="doc", text=d["text"], source=d["source"],
                               authority=d["authority"], title=d["title"], url=d["url"],
                               cite=d["cite"], audience=d["audience"]))
    return out


def step_passages(pb: pb_mod.Playbooks | None = None) -> list[Passage]:
    pb = pb or pb_mod.default()
    out = []
    for s in pb.steps:
        src = pb.sources[s.source]
        out.append(Passage(id=s.id, kind="step", text=s.text, source=s.source,
                           authority=src.authority, title=src.title, url=src.url, cite=s.cite,
                           audience=s.audience, labels=[l for r in s.match for l in r.labels],
                           phase=s.phase))
    return out


def index_text(p: Passage) -> str:
    """What gets searched: the passage plus its source name (and, for steps, the crime types)."""
    extra = f"{p.title} {p.authority}"
    if p.kind == "step":
        names = " ".join(taxonomy.LABELS.get(l, "") for l in p.labels)
        extra += f" {p.cite} {' '.join(p.labels).replace('/', ' ').replace('_', ' ')} {names}"
    return f"{p.text} {extra}"


# --------------------------------------------------------------------------- #
# Knowledge base
# --------------------------------------------------------------------------- #
class KnowledgeBase:
    def __init__(self, *, docs: list[Passage] | None = None, steps: list[Passage] | None = None,
                 index_dir: str | Path | None = None, embed=None, use_vectors: bool = True):
        self.passages: dict[str, list[Passage]] = {
            "docs": load_doc_passages() if docs is None else docs,
            "steps": step_passages() if steps is None else steps,
        }
        self.by_id = {p.id: p for ps in self.passages.values() for p in ps}
        self.index_dir = Path(index_dir or Path(config.KNOWLEDGE_DIR) / "index")
        self.use_vectors = use_vectors
        self.vector_error: str | None = None
        self._embed = embed
        self._bm25: dict[str, object] = {}
        self._chroma: dict[str, object] = {}

    # ---- BM25 (built in memory: the corpus is ~1-2k passages) ----
    def _bm25_for(self, coll: Collection):
        if coll not in self._bm25:
            import bm25s
            r = bm25s.BM25()
            r.index([tokenize(index_text(p)) or ["_empty_"] for p in self.passages[coll]],
                    show_progress=False)
            self._bm25[coll] = r
        return self._bm25[coll]

    def bm25_search(self, query: str, coll: Collection) -> list[str]:
        ps = self.passages[coll]
        if not ps:
            return []
        r = self._bm25_for(coll)
        q = [t for t in tokenize(query) if t in r.vocab_dict]
        if not q:
            return []
        idx, scores = r.retrieve([q], k=len(ps), show_progress=False)
        return [ps[int(i)].id for i, s in zip(idx[0], scores[0]) if s > 0]

    # ---- vectors (Chroma, written by scripts/build_knowledge.py) ----
    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._embed is None:
            self._embed = ollama_embedder()
        return self._embed(texts)

    def _collection(self, coll: Collection):
        if coll not in self._chroma:
            import chromadb
            client = chromadb.PersistentClient(path=str(self.index_dir / "chroma"))
            self._chroma[coll] = client.get_collection(CHROMA_NAMES[coll])
        return self._chroma[coll]

    def vector_search(self, query: str, coll: Collection, n: int = 100) -> list[str]:
        if not self.use_vectors or not self.passages[coll]:
            return []
        try:
            c = self._collection(coll)
            vec = self.embed([query_prefix(query)])[0]
            res = c.query(query_embeddings=[vec], n_results=min(n, c.count()), include=[])
            return [i for i in res["ids"][0] if i in self.by_id]
        except Exception as e:  # noqa: BLE001 - fall back to BM25, never crash
            self.vector_error = f"{type(e).__name__}: {e}"
            return []

    # ---- public ----
    def search(self, query: str, *, collection: Collection, audience: Audience,
               k: int = 4, labels: list[str] | None = None, sources: list[str] | None = None,
               mode: str | None = None) -> list[Passage]:
        """Hybrid search with filters.

        labels:  steps only - keep steps whose match patterns cover ANY of these labels.
        sources: keep passages from these source keys only.
        """
        mode = mode or config.KNOWLEDGE_MODE
        bm = self.bm25_search(query, collection) if mode != "vector" else []
        ve = self.vector_search(query, collection) if mode != "bm25" else []

        def ok(pid: str) -> bool:
            p = self.by_id[pid]
            if not p.visible_to(audience):
                return False
            if sources and p.source not in sources:
                return False
            if labels and p.kind == "step":
                return any(pb_mod.pattern_matches(pat, lab) for pat in p.labels for lab in labels)
            return True

        bm, ve = [d for d in bm if ok(d)], [d for d in ve if ok(d)]
        bm_rank = {d: r for r, d in enumerate(bm, 1)}
        ve_rank = {d: r for r, d in enumerate(ve, 1)}
        if mode == "bm25" or not ve:
            fused = [(d, None) for d in bm]
        elif mode == "vector" or not bm:
            fused = [(d, None) for d in ve]
        else:
            fused = rrf([bm, ve])

        out = []
        for d, s in fused[:k]:
            p = Passage(**{**asdict(self.by_id[d]), "bm25_rank": bm_rank.get(d),
                           "vec_rank": ve_rank.get(d), "score": s})
            out.append(p)
        return out


def build_vector_index(kb: KnowledgeBase, index_dir: str | Path, *, embed=None,
                       batch: int = 32) -> dict[str, int]:
    """(Re)create both Chroma collections from the passages. Returns counts."""
    import chromadb
    embed = embed or ollama_embedder()
    client = chromadb.PersistentClient(path=str(Path(index_dir) / "chroma"))
    counts = {}
    for coll, name in CHROMA_NAMES.items():
        try:
            client.delete_collection(name)
        except Exception:  # noqa: BLE001 - not there yet
            pass
        c = client.create_collection(name, metadata={"hnsw:space": "cosine"})
        ps = kb.passages[coll]
        for i in range(0, len(ps), batch):
            part = ps[i:i + batch]
            c.add(ids=[p.id for p in part],
                  embeddings=embed([doc_prefix(index_text(p)) for p in part]),
                  metadatas=[{"source": p.source, "audience": p.audience} for p in part])
        counts[name] = c.count()
    return counts


_default: KnowledgeBase | None = None


def default() -> KnowledgeBase:
    global _default
    if _default is None:
        _default = KnowledgeBase()
    return _default
