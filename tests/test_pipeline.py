"""End-to-end LangGraph pipeline with fake LLM / retriever / shortlister (no Ollama)."""

import pytest

from app.pipeline.graph import Pipeline
from app.services.llm import LLMError
from app.services.retrieve import Hit
from app.services.router import rule_route

UPI_COMPLAINT = (
    "Yesterday I got a call from a person saying he is from SBI customer care. He sent a link on "
    "whatsapp and asked me to scan a QR code to get a refund. I scanned it and Rs 25000 was debited "
    "from my account through UPI to fraud@ybl. I have the phone number 9876543210 of the fraudster. "
    "Please help me get my money back and block the account.")


class SchemaLLM:
    """Answers by schema name; records the prompts. Raises for names in `fail`."""

    def __init__(self, answers, fail=()):
        self.answers, self.fail, self.calls = answers, set(fail), []

    def __call__(self, system, user, schema, **kw):
        self.calls.append((schema.__name__, user))
        if schema.__name__ in self.fail:
            raise LLMError("down")
        return schema.model_validate(self.answers[schema.__name__])


class FakeRetriever:
    def search(self, text, **kw):
        return [Hit("10", "money debited via upi qr code scan", "financial_fraud/upi", 1, 2, 0.03),
                Hit("11", "fraud call asked otp", "financial_fraud/vishing", 2, 1, 0.03)]


class FakeTfidf:
    """Stands in for TfidfShortlister.ranked(); `top` sets the top-1 probability."""

    def __init__(self, top=0.62):
        self.top = top

    def ranked(self, text, k=3):
        rest = (1 - self.top) / 2
        return [("financial_fraud/upi", self.top), ("financial_fraud/vishing", rest),
                ("financial_fraud/internet_banking", rest)][:k]


ANSWERS = {
    "IntentReply": {"reason": "x", "intent": "complaint"},
    "TextFacts": {"contact_channel": "phone_call", "methods": ["qr_code_or_collect"],
                  "money_lost": True, "platforms": ["SBI"], "suspect_identifiers_mentioned": [],
                  "recency": "today_or_yesterday", "actions_taken": []},
    "OfficerNote": {"summary": "Victim lost money via a UPI QR scam.",
                    "missing_info": ["UTR number?", "time of debit?", "bank name?", "extra?"]},
}


def make(llm=None, top=0.62, **kw):
    return Pipeline(llm=llm or SchemaLLM(ANSWERS), retriever=FakeRetriever(),
                    label_model=FakeTfidf(top), **{"triage_mode": "rules", **kw})


def run(p, text):
    return p.graph.invoke({"text": text, "timings": {}, "errors": []})


def test_complaint_full_path():
    llm = SchemaLLM(ANSWERS)
    out = run(make(llm), UPI_COMPLAINT)
    assert out["intent"] == "complaint" and out["route"]["source"] == "rule"
    c = out["classification"]
    assert c["label"] == "financial_fraud/upi" and c["source"] == "tfidf_logreg"
    assert c["confidence"] == 0.62 and not c["low_confidence"] and len(c["top3"]) == 3
    # the LLM never picks the label
    assert "Choice" not in [n for n, _ in llm.calls]
    assert out["facts"]["identifiers"]["phones"] == ["9876543210"]
    assert out["plan"]["citizen"] and out["plan"]["cyber_cell"]
    assert all(s["url"].startswith("https://") and s["cite"] for aud in out["plan"].values()
               for s in aud)
    assert out["summary"]["priority"] == 5          # money lost + golden hour
    assert out["hits"] == []                        # confident -> no similar cases needed
    assert out["summary"]["officer_note"]["source"] == "llm"
    assert len(out["summary"]["officer_note"]["missing_info"]) == 3   # capped
    assert not out["errors"]
    assert {"sanitize", "route", "classify", "extract", "playbook", "similar",
            "summarise"} <= set(out["timings"])


def test_low_confidence_shows_similar_cases_but_keeps_tfidf_label():
    out = run(make(top=0.2), UPI_COMPLAINT)
    assert out["classification"]["low_confidence"]
    assert len(out["hits"]) == 2 and out["knn_label"] == "financial_fraud/upi"
    assert out["classification"]["label"] == "financial_fraud/upi"


def test_similar_cases_off_and_always():
    assert run(make(top=0.2, similar_cases="off"), UPI_COMPLAINT)["hits"] == []
    assert len(run(make(top=0.9, similar_cases="always"), UPI_COMPLAINT)["hits"]) == 2


def test_forced_complaint_skips_router():
    llm = SchemaLLM(ANSWERS)
    out = make(llm).graph.invoke({"text": "is this a scam? I paid Rs 500", "forced_intent": "complaint",
                                  "timings": {}, "errors": []})
    assert out["intent"] == "complaint" and out["route"]["source"] == "user"
    assert "IntentReply" not in [n for n, _ in llm.calls] and out["plan"]["citizen"]


def test_small_talk_stops_early():
    llm = SchemaLLM(ANSWERS)
    out = run(make(llm), "hello")
    assert out["intent"] == "small_talk" and "1930" in out["reply"]
    assert "classification" not in out and llm.calls == []


def test_help_question_returns_cited_steps_only():
    out = run(make(), "how do I block my debit card")
    assert out["intent"] == "help_question"
    steps = out["help"]["steps"]
    assert steps and all(s["url"] and s["cite"] for s in steps)
    assert "classification" not in out


def test_scam_check_uses_signs_and_patterns_not_the_classifier():
    llm = SchemaLLM(ANSWERS)
    out = run(make(llm), "I got an SMS saying my KYC will be blocked today, click this link "
                         "bit.ly/x and enter OTP. Is this a scam?")
    assert out["intent"] == "scam_check"
    assert "classification" not in out and "facts" not in out
    sc = out["scam"]
    assert sc["verdict"] == "likely_scam"
    assert {"urgency", "asks_secret", "link", "kyc"} <= {x["id"] for x in sc["signs"]}
    assert sc["patterns"][0]["id"] == "fake_kyc"
    assert sc["steps"] and all(s["url"].startswith("https://") and s["cite"] for s in sc["steps"])
    assert any(s["id"] == "CIT-FIN-07" for s in sc["steps"])   # Chakshu
    assert sc["followup_questions"] and llm.calls == []


def test_llm_down_falls_back_and_never_crashes():
    llm = SchemaLLM(ANSWERS, fail={"TextFacts", "IntentReply", "OfficerNote"})
    out = run(make(llm), UPI_COMPLAINT)
    assert out["summary"]["officer_note"]["source"] == "fallback_rules"
    assert out["classification"]["label"] == "financial_fraud/upi"
    assert out["facts"]["source"] == "regex_only"
    assert out["plan"]["citizen"]


@pytest.mark.parametrize("text,intent", [
    ("hi", "small_talk"), ("Thank you!", "small_talk"),
    ("is this link safe? bit.ly/abc", "scam_check"),
    ("how can I report a fake profile", "help_question"),
    ("how can I get back the money debited from my account", None),  # loss story -> not a how-to
])
def test_rule_router(text, intent):
    r = rule_route(text)
    assert (r.intent if r else None) == intent
