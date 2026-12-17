"""Build the RAG knowledge base from the official documents.

    knowledge/manifest.json ──► download ──► knowledge/raw/<file>
                                               │ convert (PDF: PyMuPDF per page, HTML: BeautifulSoup)
                                               ▼
                               clean text ──► sentences ──► chunks (~180 words, 1-sentence overlap)
                                               │
                                               ▼
                               knowledge/chunks.jsonl   (reviewable text, one chunk per line)
                                               │ + the 79 playbook steps
                                               ▼
                               knowledge/index/chroma   (two collections: official_docs, playbook_steps)

Usage:
    uv run python scripts/build_knowledge.py download     # fetch every non-manual file that is missing
    uv run python scripts/build_knowledge.py chunks       # raw -> chunks.jsonl + per-document report
    uv run python scripts/build_knowledge.py index        # chunks + steps -> Chroma (needs Ollama)
    uv run python scripts/build_knowledge.py all          # the three in order
    uv run python scripts/build_knowledge.py search "is digital arrest real" [--audience cyber_cell]

Needs the `knowledge` dependency group: uv sync --group knowledge
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config  # noqa: E402
from app.services import knowledge as kmod  # noqa: E402
from app.services import playbooks as pb_mod  # noqa: E402

KDIR = Path(config.KNOWLEDGE_DIR)
RAW = KDIR / "raw"
MANIFEST = KDIR / "manifest.json"
CHUNKS = KDIR / "chunks.jsonl"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}

MIN_LINE_WORDS = 6        # HTML lines shorter than this are menus/buttons, not content
REPEAT_SHARE = 0.3        # PDF lines on >= 30% of pages are headers/footers
BLOCK_TAGS = ["p", "li", "td", "th", "dd", "dt", "h1", "h2", "h3", "h4", "h5", "h6",
              "blockquote", "pre", "div", "section", "article"]


def manifest() -> list[dict]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["documents"]


# --------------------------------------------------------------------------- #
# Download
# --------------------------------------------------------------------------- #
def download() -> None:
    import httpx
    RAW.mkdir(parents=True, exist_ok=True)
    for d in manifest():
        path = RAW / d["file"]
        if path.exists():
            print(f"  have     {d['file']}")
            continue
        if d.get("manual"):
            print(f"  MANUAL   {d['file']:34} <- {d['download']}")
            continue
        try:
            r = httpx.get(d["download"], headers=UA, timeout=httpx.Timeout(120, connect=30),
                          follow_redirects=True)
            if r.status_code == 200 and len(r.content) > 2000:
                path.write_bytes(r.content)
                print(f"  got      {d['file']} ({len(r.content) // 1024} KB)")
            else:
                print(f"  FAILED   {d['file']} HTTP {r.status_code}")
        except Exception as e:  # noqa: BLE001
            print(f"  FAILED   {d['file']} {type(e).__name__}")


# --------------------------------------------------------------------------- #
# Convert
# --------------------------------------------------------------------------- #
def _clean(s: str) -> str:
    s = s.replace("­", "").replace("", " ").replace("", " ")
    return re.sub(r"\s+", " ", s).strip()


def pdf_units(path: Path) -> list[tuple[int, str]]:
    """(page, sentence) units. Lines repeated on many pages (headers/footers) are dropped."""
    import pymupdf
    doc = pymupdf.open(path)
    pages = [pg.get_text("text") for pg in doc]
    line_pages = Counter()
    for t in pages:
        for ln in {_clean(x) for x in t.splitlines() if _clean(x)}:
            line_pages[ln] += 1
    repeated = {ln for ln, c in line_pages.items()
                if len(pages) >= 4 and c >= max(3, REPEAT_SHARE * len(pages))}
    units: list[tuple[int, str]] = []
    for no, t in enumerate(pages, start=1):
        lines = [_clean(x) for x in t.splitlines()]
        lines = [x for x in lines if x and x not in repeated
                 and not re.fullmatch(r"(page\s*)?\d+(\s*(of|/)\s*\d+)?", x, re.I)]
        text = " ".join(lines)
        text = re.sub(r"(\w)- (\w)", r"\1\2", text)          # re-join hyphenated line breaks
        units += [(no, s) for s in kmod.split_sentences(text)]
    return units


def html_units(path: Path) -> list[tuple[None, str]]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "noscript",
                     "svg", "button", "select", "iframe"]):
        tag.decompose()
    # Take the innermost block elements (a paragraph, list item, table cell...) as one
    # piece of text each: inline tags (<span>, <a>, <b>) inside them are joined with
    # spaces, so a sentence split over several tags stays one sentence.
    blocks = [b for b in soup.find_all(BLOCK_TAGS) if not b.find(BLOCK_TAGS)]
    seen, units = set(), []
    for b in blocks:
        for part in b.get_text(" ").split("\n"):  # <br>-separated lines inside a block
            line = _clean(part)
            if len(line.split()) < MIN_LINE_WORDS or line in seen:
                continue
            seen.add(line)
            units += [(None, s) for s in kmod.split_sentences(line)]
    return units


def build_chunks() -> None:
    pb = pb_mod.default()
    rows, report = [], []
    for d in manifest():
        path = RAW / d["file"]
        if not path.exists():
            report.append((d["file"], "MISSING" + (" (manual download)" if d.get("manual") else ""), 0, 0))
            continue
        if d["source"] not in pb.sources:
            raise SystemExit(f"{d['file']}: source {d['source']!r} is not in sources.json")
        src = pb.sources[d["source"]]
        units = pdf_units(path) if path.suffix == ".pdf" else html_units(path)
        chunks = kmod.chunk_units(units)
        for n, c in enumerate(chunks, start=1):
            rows.append({"id": f"{d['source']}#{n:03d}", "source": d["source"],
                         "authority": src.authority, "title": src.title, "url": src.url,
                         "cite": f"p. {c['page']}" if c["page"] else "web page",
                         "audience": d["audience"], "words": c["words"], "text": c["text"]})
        report.append((d["file"], d["audience"], len(chunks), sum(c["words"] for c in chunks)))

    CHUNKS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{'file':38} {'audience':11} {'chunks':>6} {'words':>7}")
    for f, a, n, w in report:
        print(f"{f:38} {a:11} {n:6} {w:7}")
    print(f"\n{len(rows)} chunks -> {CHUNKS}")


# --------------------------------------------------------------------------- #
# Index
# --------------------------------------------------------------------------- #
def build_index() -> None:
    kb = kmod.KnowledgeBase(use_vectors=False)
    print(f"embedding {len(kb.passages['docs'])} document chunks + {len(kb.passages['steps'])} steps ...")
    counts = kmod.build_vector_index(kb, KDIR / "index")
    print(counts)


def search(query: str, audience: str, k: int) -> None:
    kb = kmod.KnowledgeBase()
    for coll in ("steps", "docs"):
        print(f"\n== {coll} ({audience}) ==")
        for p in kb.search(query, collection=coll, audience=audience, k=k):
            print(f"[{p.id}] bm25={p.bm25_rank} vec={p.vec_rank} | {p.authority} | {p.cite}")
            print("   ", p.text[:260].replace("\n", " "), "...")
    if kb.vector_error:
        print("\n(vector search unavailable, BM25 only:", kb.vector_error, ")")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["download", "chunks", "index", "all", "search"])
    ap.add_argument("query", nargs="?")
    ap.add_argument("--audience", default="citizen", choices=["citizen", "cyber_cell"])
    ap.add_argument("-k", type=int, default=4)
    a = ap.parse_args()
    if a.cmd in ("download", "all"):
        download()
    if a.cmd in ("chunks", "all"):
        build_chunks()
    if a.cmd in ("index", "all"):
        build_index()
    if a.cmd == "search":
        search(a.query or "", a.audience, a.k)


if __name__ == "__main__":
    main()
