"""Classifier and fact-form logic with a FAKE llm (no Ollama needed)."""

import typing

import pytest
from pydantic import ValidationError

from app import taxonomy
from app.services.classify import Classifier, _choice_schema
from app.services.extract import extract_facts
from app.services.llm import LLMError


class FakeLLM:
    """Returns scripted answers in order and records what it was shown."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, system, user, schema, **kw):
        self.calls.append({"system": system, "user": user, "schema": schema})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return schema.model_validate(answer)


def allowed(schema, field):
    return set(typing.get_args(schema.model_fields[field].annotation))


def test_schema_rejects_invented_label():
    schema = _choice_schema(["financial_fraud/upi", "hacking/email_hacking"], "label")
    with pytest.raises(ValidationError):
        schema.model_validate({"reason": "x", "label": "upi_scam"})
    assert schema.model_json_schema()["properties"]["label"]["enum"] == [
        "financial_fraud/upi", "hacking/email_hacking"]


def test_flat_shows_all_29():
    llm = FakeLLM({"reason": "paid via gpay", "label": "financial_fraud/upi"})
    out = Classifier("flat", llm=llm).classify("paid on gpay to a fake seller")
    assert out.label == "financial_fraud/upi" and out.source == "llm"
    assert allowed(llm.calls[0]["schema"], "label") == set(taxonomy.LABEL_IDS)


def test_two_step_single_sub_category_needs_one_call():
    llm = FakeLLM({"reason": "files encrypted", "category": "ransomware"})
    out = Classifier("two_step", llm=llm).classify("all my files are encrypted")
    assert out.label == "ransomware/general" and len(llm.calls) == 1


def test_two_step_second_call_only_offers_that_category():
    llm = FakeLLM({"reason": "money", "category": "financial_fraud"},
                  {"reason": "call", "label": "financial_fraud/vishing"})
    out = Classifier("two_step", llm=llm).classify("bank man called and took otp")
    assert out.label == "financial_fraud/vishing" and out.category == "financial_fraud"
    assert allowed(llm.calls[1]["schema"], "label") == set(taxonomy.subs_of("financial_fraud"))


def test_shortlist_offers_only_candidates():
    shortlister = lambda text, k: ["financial_fraud/upi", "financial_fraud/ewallet"][:k]
    llm = FakeLLM({"reason": "wallet", "label": "financial_fraud/ewallet"})
    out = Classifier("shortlist", shortlister=shortlister, k=2, llm=llm).classify("paytm wallet")
    assert out.label == "financial_fraud/ewallet"
    assert out.candidates == ["financial_fraud/upi", "financial_fraud/ewallet"]
    assert allowed(llm.calls[0]["schema"], "label") == set(out.candidates)


def test_fallbacks():
    out = Classifier("flat", llm=FakeLLM(LLMError("down"))).classify("text")
    assert (out.label, out.source) == (taxonomy.CATCH_ALL, "fallback_default")

    shortlister = lambda text, k: ["financial_fraud/upi", "hacking/email_hacking"][:k]
    out = Classifier("shortlist", shortlister=shortlister,
                     llm=FakeLLM(LLMError("down"))).classify("text")
    assert (out.label, out.source) == ("financial_fraud/upi", "fallback_tfidf")


def test_fact_form_grounding_and_regex_merge():
    text = "Got a WhatsApp call from 9876543210, he said my SBI KYC expired, I shared the OTP"
    llm = FakeLLM({"contact_channel": "whatsapp", "methods": ["otp_shared", "fake_kyc_update"],
                   "money_lost": None, "platforms": ["SBI", "PhonePe"],  # PhonePe not in text
                   "suspect_identifiers_mentioned": [], "recency": None, "actions_taken": []})
    form = extract_facts(text, llm=llm)
    assert form.source == "llm"
    assert form.text.platforms == ["SBI"]
    assert form.text.suspect_identifiers_mentioned == ["phone_number"]
    assert form.identifiers.phones == ["9876543210"]


def test_fact_form_survives_llm_failure():
    form = extract_facts("paid rs 500 to abc@ybl", llm=FakeLLM(LLMError("down")))
    assert form.source == "regex_only"
    assert form.identifiers.upi_ids == ["abc@ybl"] and form.text.methods == []


def test_grounding_drops_unsupported_recency_and_kinds():
    base = {"contact_channel": None, "methods": [], "money_lost": True, "platforms": ["bank"],
            "suspect_identifiers_mentioned": ["email_address"], "actions_taken": []}
    no_time = "fraudster took my money through a fake job offer"
    form = extract_facts(no_time, llm=FakeLLM({**base, "recency": "today_or_yesterday"}))
    assert form.text.recency is None
    assert form.text.platforms == []                      # "bank" is too generic
    assert form.text.suspect_identifiers_mentioned == []  # no mail word in the text

    with_time = "kal mere account se paise kat gaye, fraud ka email bhi aaya"
    form = extract_facts(with_time, llm=FakeLLM({**base, "recency": "today_or_yesterday"}))
    assert form.text.recency == "today_or_yesterday"
    assert form.text.suspect_identifiers_mentioned == ["email_address"]


def test_strict_schema_requires_every_field():
    from app.schemas.facts import TextFacts
    from app.services.llm import strict_schema
    js = strict_schema(TextFacts)
    assert set(js["required"]) == set(TextFacts.model_fields)
