"""RAG triage (app/services/triage.py) with a fake LLM and a BM25-only knowledge base (no Ollama)."""

import re

import pytest
from pydantic import ValidationError

from app import config
from app.pipeline.graph import Pipeline
from app.services import triage
from app.services.knowledge import KnowledgeBase, Passage, step_passages
from app.services.llm import LLMError

UPI = ("Yesterday a man said he is from SBI customer care, sent a link on whatsapp, I scanned the QR "
       "and Rs 25000 was debited through UPI to fraud@ybl. Please help me get my money back.")

DOC = Passage(id="rbi_liability_2017#003", kind="doc", source="rbi_liability_2017", authority="RBI",
              title="Customer Protection - Limiting Liability", url="https://rbi.org.in/x", cite="p. 3",
              audience="all",
              text="A customer who reports an unauthorised electronic transaction within three working "
                   "days has zero liability.")


@pytest.fixture(autouse=True)
def no_rerank(monkeypatch):
    monkeypatch.setattr(config, "TRIAGE_RERANK", False)


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase(docs=[DOC], steps=step_passages(), use_vectors=False)


class FakeLLM:
    """Understanding -> fixed reading; Answer -> one sentence per passage given (or `sentences`)."""

    def __init__(self, money="yes", when="unknown", sentences=None, fail=()):
        self.money, self.when, self.sentences, self.fail = money, when, sentences, set(fail)
        self.calls = []

    def __call__(self, system, user, schema, **kw):
        self.calls.append(schema.__name__)
        if schema.__name__ in self.fail:
            raise LLMError("down")
        if schema.__name__ == "Understanding":
            return schema.model_validate({
                "summary": "Money lost via a UPI QR scam.", "money_lost": self.money, "when": self.when,
                "how_contacted": "phone call", "platforms": ["WhatsApp", "Telegram"],
                "already_done": [], "tactics": ["fake customer care"],
                "search_query": "UPI fraud money lost QR code fake customer care"})
        ids = re.findall(r"^\[([^\]]+)\] (?:STEP|DOC)", user, flags=re.M)
        if self.sentences is not None:
            sents = [{"text": t, "cites": [ids[i] for i in c if i < len(ids)]} for t, c in self.sentences]
        else:  # skip the 1930 step on purpose: the safety rule must add it back
            sents = [{"text": f"Do this: {i}.", "cites": [i]} for i in ids if i != "CIT-FIN-01"]
        return schema.model_validate({"sentences": sents})


def test_cite_schema_only_accepts_retrieved_ids():
    schema = triage._answer_schema(["CIT-FIN-01", "rbi#1"])
    schema.model_validate({"sentences": [{"text": "x", "cites": ["CIT-FIN-01"]}]})
    with pytest.raises(ValidationError):
        schema.model_validate({"sentences": [{"text": "x", "cites": ["MADE-UP-1"]}]})


def test_money_lost_always_gets_1930(kb):
    out = triage.triage(UPI, "financial_fraud/upi", llm=FakeLLM(money="yes"), kb=kb)
    cit = out["citizen"]
    assert any("CIT-FIN-01" in s["cites"] for s in cit["sentences"])
    assert "CIT-FIN-01" in cit["safety_added"]
    assert "CIT-FIN-01" in {s["id"] for s in cit["steps"]}
    assert any("CC-ALL-01" in s["cites"] for s in out["cyber_cell"]["sentences"])


def test_every_sentence_cited_and_every_cite_resolvable(kb):
    out = triage.triage(UPI, "financial_fraud/upi", llm=FakeLLM(), kb=kb)
    for aud in ("citizen", "cyber_cell"):
        t = out[aud]
        assert t["sentences"]
        for s in t["sentences"]:
            assert s["cites"] and all(c in t["passages"] for c in s["cites"])
            assert all(t["passages"][c]["url"].startswith("https://") for c in s["cites"])


def test_officer_steps_are_cyber_cell_only_and_citizen_gets_no_officer_steps(kb):
    out = triage.triage(UPI, "financial_fraud/upi", llm=FakeLLM(), kb=kb)
    assert all(s["audience"] == "citizen" for s in out["citizen"]["steps"])
    assert all(s["audience"] == "cyber_cell" for s in out["cyber_cell"]["steps"])


def test_invented_number_and_uncited_sentence_are_dropped(kb):
    llm = FakeLLM(sentences=[("Call 9999911111 for a refund.", [0]),   # number in no source
                             ("Stay calm.", []),                        # no citation
                             ("Report the fraud on the portal.", [0]),
                             ("Tell your bank.", [1])])
    t = triage.triage(UPI, "financial_fraud/upi", llm=llm, kb=kb)["citizen"]
    texts = [s["text"] for s in t["sentences"]]
    assert not any("9999911111" in x for x in texts) and "Stay calm." not in texts
    assert "Report the fraud on the portal." in texts
    assert any("number not in complaint" in g for g in t["guard_log"])


def test_csam_never_says_screenshot_and_gets_do_not_download(kb):
    out = triage.triage("someone sent me child abuse video on telegram group", "csam/general",
                        llm=FakeLLM(money="no"), kb=kb)
    cit = out["citizen"]
    cited = {c for s in cit["sentences"] for c in s["cites"]}
    assert "CIT-ALL-02" not in cited and "CIT-ALL-02" not in {s["id"] for s in cit["steps"]}
    assert "CIT-SEX-02" in cited
    assert "CIT-FIN-01" not in cit["safety_added"]  # money not lost: no forced 1930 rule


def test_llm_down_falls_back_to_verbatim_steps(kb):
    out = triage.triage(UPI, "financial_fraud/upi", llm=FakeLLM(fail={"Understanding", "Answer"}), kb=kb)
    t = out["citizen"]
    assert t["source"] == "fallback_verbatim" and len(t["sentences"]) >= 2
    step_text = {s["id"]: s["text"] for s in t["steps"]}
    for s in t["sentences"]:
        assert s["text"] == step_text[s["cites"][0]]  # word for word
    assert out["understanding"]["source"] == "fallback"


def test_grounding_platforms_and_recency(kb):
    u = triage.understand(UPI, "financial_fraud/upi", llm=FakeLLM(when="older"))
    assert u["platforms"] == ["WhatsApp"]          # Telegram is not in the complaint
    assert u["when"] == "today_or_yesterday"       # "Yesterday" wins over the LLM
    u2 = triage.understand("money debited via upi", "financial_fraud/upi",
                           llm=FakeLLM(when="today_or_yesterday"))
    assert u2["when"] == "unknown"                 # no time word in the complaint


class FakeFusion:
    def classify(self, text, top=3):
        return {"ranked": [("financial_fraud/upi", 0.7), ("financial_fraud/vishing", 0.2),
                           ("financial_fraud/internet_banking", 0.1)][:top],
                "model_top": "financial_fraud/upi", "vote_top": "financial_fraud/upi",
                "alpha": 0.8, "k": 10, "hits": [], "source": "hingroberta+rag"}


def test_pipeline_rag_mode_end_to_end(kb):
    from app.services.router import INTENTS  # noqa: F401 - router is rule-first here
    p = Pipeline(llm=FakeLLM(when="older"), label_model=FakeFusion(), triage_mode="rag", kb=kb)
    out = p.graph.invoke({"text": UPI, "timings": {}, "errors": [], "forced_intent": "complaint"})
    assert out["errors"] == []
    assert out["classification"]["source"] == "hingroberta+rag"
    assert out["plan"]["citizen"] and all(s["url"] for s in out["plan"]["citizen"])
    assert out["summary"]["priority"] == 5           # fraud 3 + money lost + golden hour
    assert "golden hour" in " ".join(out["summary"]["priority_reasons"])
    assert "facts" not in out                         # no fact form in the RAG design
