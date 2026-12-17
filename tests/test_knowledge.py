"""Knowledge base for RAG generation: chunking, filters, fallbacks, and the real manifest."""

import json
from pathlib import Path

import pytest

from app.services import knowledge as k
from app.services import playbooks as pb_mod

ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------- #
# chunking
# --------------------------------------------------------------------------- #
def test_split_sentences():
    s = k.split_sentences("Call 1930 now. Report at cybercrime.gov.in! Keep the SMS; it is evidence.")
    # ";" followed by lowercase is not a sentence end
    assert s == ["Call 1930 now.", "Report at cybercrime.gov.in!", "Keep the SMS; it is evidence."]
    assert k.split_sentences("") == []


def test_split_keeps_abbreviation_like_numbers_together():
    # "Rs. 500" / "para 6." followed by lowercase must not split
    assert len(k.split_sentences("He paid Rs. 500 to the caller. then left.")) == 1


def _units(n_sent, words_each=20, page=1):
    return [(page, " ".join([f"w{i}"] * words_each) + ".") for i in range(n_sent)]


def test_chunks_reach_target_and_overlap():
    chunks = k.chunk_units(_units(20), target=60, max_words=100, overlap=1)
    assert all(c["words"] <= 100 for c in chunks)
    # each chunk starts with the last sentence of the previous one
    for a, b in zip(chunks, chunks[1:]):
        last = a["text"].split(". ")[-1]
        assert b["text"].startswith(last.rstrip("."))


def test_long_sentence_is_cut():
    chunks = k.chunk_units([(3, " ".join(["x"] * 700))], target=180, max_words=300)
    assert [c["words"] for c in chunks] == [300, 300, 100]
    assert all(c["page"] == 3 for c in chunks)


def test_tail_is_not_a_duplicate_of_the_overlap():
    chunks = k.chunk_units(_units(3), target=60, max_words=100, overlap=1)
    assert len(chunks) == 1


def test_page_is_first_page_of_chunk():
    units = _units(2, page=4) + _units(2, page=5)
    assert k.chunk_units(units, target=1000)[0]["page"] == 4


# --------------------------------------------------------------------------- #
# search with fakes
# --------------------------------------------------------------------------- #
def _p(pid, text, *, kind="doc", source="ncrp", audience="all", labels=None):
    return k.Passage(id=pid, kind=kind, text=text, source=source, authority="A", title="T",
                     url="https://x", cite="p. 1", audience=audience, labels=labels or [])


DOCS = [
    _p("ncrp#001", "Call the 1930 helpline to report cyber fraud quickly."),
    _p("mitre#001", "Adversaries encrypt data for impact, ransomware tactic.", source="mitre_t1486",
       audience="cyber_cell"),
    _p("rbi#001", "Zero liability if the customer reports an unauthorised transaction within three days.",
       source="rbi_liability_2017"),
]
STEPS = [
    _p("CIT-1", "Report the UPI fraud on 1930.", kind="step", audience="citizen",
       labels=["financial_fraud/*"]),
    _p("CIT-2", "Report the fake profile to the platform.", kind="step", audience="citizen",
       labels=["social_media_crime/fake_profile"]),
    _p("CC-1", "Freeze the beneficiary account and request UPI logs.", kind="step",
       audience="cyber_cell", labels=["financial_fraud/*"]),
]


def kb(**kw):
    return k.KnowledgeBase(docs=DOCS, steps=STEPS, use_vectors=False, **kw)


def test_citizen_never_sees_cyber_cell_documents():
    hits = kb().search("ransomware encrypt data", collection="docs", audience="citizen", mode="bm25")
    assert all(h.id != "mitre#001" for h in hits)
    hits = kb().search("ransomware encrypt data", collection="docs", audience="cyber_cell", mode="bm25")
    assert hits[0].id == "mitre#001"


def test_digits_are_searchable():
    hits = kb().search("1930", collection="docs", audience="citizen", mode="bm25")
    assert hits[0].id == "ncrp#001"


def test_step_label_filter_uses_playbook_patterns():
    hits = kb().search("report", collection="steps", audience="citizen", mode="bm25",
                       labels=["financial_fraud/upi_fraud"])
    assert [h.id for h in hits] == ["CIT-1"]


def test_step_audience_filter():
    hits = kb().search("freeze beneficiary account", collection="steps", audience="citizen", mode="bm25")
    assert all(h.id != "CC-1" for h in hits)


def test_source_filter():
    hits = kb().search("report transaction helpline", collection="docs", audience="citizen",
                       mode="bm25", sources=["rbi_liability_2017"])
    assert [h.source for h in hits] == ["rbi_liability_2017"]


def test_missing_vector_index_falls_back_to_bm25(tmp_path):
    base = k.KnowledgeBase(docs=DOCS, steps=STEPS, index_dir=tmp_path, embed=lambda t: [[0.0]] * len(t))
    hits = base.search("1930 helpline", collection="docs", audience="citizen", mode="hybrid")
    assert hits and hits[0].id == "ncrp#001"
    assert base.vector_error


def test_no_match_returns_empty():
    assert kb().search("zzzz qqqq", collection="docs", audience="citizen", mode="bm25") == []


# --------------------------------------------------------------------------- #
# the real knowledge files
# --------------------------------------------------------------------------- #
def test_manifest_points_at_known_sources():
    sources = pb_mod.default().sources
    docs = json.loads((ROOT / "knowledge" / "manifest.json").read_text(encoding="utf-8"))["documents"]
    files = [d["file"] for d in docs]
    assert len(files) == len(set(files))
    for d in docs:
        assert d["source"] in sources, d
        assert d["audience"] in ("all", "cyber_cell"), d


def test_real_chunks_are_citable():
    path = ROOT / "knowledge" / "chunks.jsonl"
    if not path.exists():
        pytest.skip("knowledge/chunks.jsonl not built")
    sources = pb_mod.default().sources
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert r["source"] in sources
        assert r["url"].startswith("https://")
        assert 0 < r["words"] <= 300


def test_every_playbook_step_becomes_a_passage():
    ps = k.step_passages()
    assert len(ps) == len(pb_mod.default().steps)
    assert all(p.url.startswith("https://") and p.cite for p in ps)
