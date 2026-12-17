"""C6 retrieval logic: RRF, kNN vote, mode handling, rerank order (no index on disk needed)."""

import json

import pytest

from app.services.retrieve import Hit, HybridRetriever, knn_vote, rrf, tokenize


def test_rrf_rewards_documents_found_by_both():
    fused = rrf([["a", "b", "c"], ["c", "d", "a"]])
    ids = [d for d, _ in fused]
    assert ids[0] == "a"            # rank 1 + rank 3
    assert ids[1] == "c"            # rank 3 + rank 1 (tie broken by id)
    assert set(ids) == {"a", "b", "c", "d"}
    assert fused[0][1] == pytest.approx(1 / 61 + 1 / 63)


def test_rrf_empty_lists():
    assert rrf([[], []]) == []
    assert [d for d, _ in rrf([["x"], []])] == ["x"]


def test_knn_vote_majority_and_tie_break():
    hits = [Hit("1", "", "a"), Hit("2", "", "b"), Hit("3", "", "b"), Hit("4", "", "a")]
    assert knn_vote(hits) == "a"    # 2-2 tie -> the best-ranked label
    assert knn_vote(hits[1:]) == "b"
    assert knn_vote([]) is None


def test_tokenize_drops_digits_punct_and_stopwords():
    assert tokenize("My Rs 5000 was DEBITED via UPI!! paise kat gaye") == [
        "rs", "debited", "via", "upi", "paise", "kat", "gaye"]


@pytest.fixture
def retriever(tmp_path):
    (tmp_path / "docs.json").write_text(json.dumps({
        "ids": ["1", "2", "3", "4"],
        "texts": ["upi fraud money debited", "instagram fake profile", "otp shared bank call",
                  "email hacked password"],
        "labels": ["financial_fraud/upi", "social_media_crime/fake_profile",
                   "financial_fraud/vishing", "hacking/email_hacking"]}))
    r = HybridRetriever(tmp_path, reranker=lambda q, docs: [len(d) for d in docs])
    r.bm25_search = lambda text, n: ["1", "3", "2"]
    r.vector_search = lambda text, n: ["3", "4"]
    return r


def test_modes(retriever):
    assert [h.id for h in retriever.search("q", k=4, mode="bm25")] == ["1", "3", "2"]
    assert [h.id for h in retriever.search("q", k=4, mode="vector")] == ["3", "4"]
    hyb = retriever.search("q", k=4, mode="hybrid")
    assert hyb[0].id == "3" and hyb[0].bm25_rank == 2 and hyb[0].vec_rank == 1
    rer = retriever.search("q", k=2, mode="hybrid_rerank")   # fake reranker = text length
    assert [h.id for h in rer] == ["1", "2"]  # longest texts: 23 and 22 chars
    assert all(h.rerank_score is not None for h in rer)
    assert len(rer) == 2


def test_unknown_mode(retriever):
    with pytest.raises(ValueError):
        retriever.search("q", mode="magic")


def test_index_has_no_heldout_rows():
    """If the real index exists, none of its ids may be a val/test row."""
    from pathlib import Path

    import pandas as pd
    docs = Path("data/i4c_cyberguard/index/docs.json")
    split = Path("data/i4c_cyberguard/split.csv")
    if not (docs.exists() and split.exists()):
        pytest.skip("index not built")
    ids = set(json.loads(docs.read_text(encoding="utf-8"))["ids"])
    sp = pd.read_csv(split)
    held = set(sp.loc[sp["split"] != "train", "id"].astype(str))
    assert not ids & held
