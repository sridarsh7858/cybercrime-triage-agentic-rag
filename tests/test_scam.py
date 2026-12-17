"""Scam check: warning signs, pattern RAG, and the scam -> complaint draft guard (no Ollama)."""

import pytest

from app.services import scam
from app.services.llm import LLMError


def llm_returning(text):
    def llm(system, user, schema, **kw):
        return schema.model_validate({"complaint": text})
    return llm


def llm_down(*a, **k):
    raise LLMError("down")


@pytest.mark.parametrize("text,pattern", [
    ("This is CBI officer, a parcel with drugs was found in your name, you are under digital arrest, "
     "stay on the video call and transfer money for verification", "digital_arrest"),
    ("Dear customer your electricity connection will be cut tonight at 9.30 pm because last month "
     "bill was not updated. Contact electricity officer 9876543210", "utility_bill"),
    ("Part time job, earn Rs 3000 per day by liking youtube videos, join our telegram", "job_task"),
    ("Join our VIP whatsapp group for stock tips and IPO, guaranteed returns, double money", "investment_trading"),
])
def test_known_patterns_are_matched(text, pattern):
    out = scam.check(text)
    assert out["patterns"] and out["patterns"][0]["id"] == pattern
    assert out["verdict"] == "likely_scam"
    assert all(s["cite"] and s["url"].startswith("https://") for s in out["steps"])


def test_digital_arrest_cites_the_mha_advisory():
    out = scam.check("CBI officer says digital arrest, parcel drugs, video call, pay to settle")
    assert any("pib.gov.in" in s["url"] for s in out["pattern_sources"])


def test_harmless_message_has_no_signs():
    out = scam.check("Hi, are we still meeting for lunch on Sunday?")
    assert out["verdict"] == "no_clear_signs" and out["signs"] == [] and out["steps"] == []


def test_every_pattern_points_at_real_playbook_steps():
    scam._library.cache_clear()
    scam._library()  # raises on an unknown step id or source


def test_no_engagement_is_a_report_not_a_complaint():
    out = scam.convert("KYC blocked today click bit.ly/x", scam.ScamAnswers(), llm=llm_down)
    assert out["action"] == "report_only" and "draft" not in out
    assert [s["id"] for s in out["steps"]] == ["CIT-FIN-07", "CIT-ALL-02"]


def test_engaged_llm_draft_is_used_when_grounded():
    a = scam.ScamAnswers(shared_details=True, paid_money=True, amount="Rs 5000", when="today")
    good = "I got an SMS that my KYC expires. I clicked and shared my OTP, and I lost Rs 5000 today."
    out = scam.convert("Your KYC expires today, click bit.ly/x", a, llm=llm_returning(good))
    assert out["action"] == "draft" and out["source"] == "llm" and out["draft"].startswith(good)
    assert "bit.ly/x" in out["draft"]       # suspect link re-added for the cyber cell
    assert {s["id"] for s in out["steps"]} == {"CIT-FIN-01", "CIT-FIN-02"}


def test_draft_with_invented_number_falls_back_to_template():
    a = scam.ScamAnswers(paid_money=True, amount="Rs 5000")
    bad = "I lost Rs 50000 to account 123456789 on 12 March."
    out = scam.draft_complaint("KYC expires, click bit.ly/x", a, llm=llm_returning(bad))
    assert out["source"] == "template" and "invented" in out["error"]
    assert "Rs 5000" in out["draft"] and "50000" not in out["draft"]


def test_draft_that_hides_the_loss_falls_back():
    a = scam.ScamAnswers(paid_money=True)
    out = scam.draft_complaint("KYC expires", a, llm=llm_returning("I received an SMS about KYC."))
    assert out["source"] == "template" and "lost money" in out["draft"]


def test_llm_down_gives_template():
    a = scam.ScamAnswers(clicked_link=True)
    out = scam.draft_complaint("click bit.ly/x", a, llm=llm_down)
    assert out["source"] == "template" and "clicked the link" in out["draft"]


def test_llm_draft_keeps_suspect_identifiers_and_time():
    a = scam.ScamAnswers(clicked_link=True, when="today morning")
    msg = "KYC expires, update at bit.ly/sbi-kyc or call 9123456789"
    out = scam.draft_complaint(msg, a, llm=llm_returning("I got an SMS about KYC and clicked the link."))
    assert out["source"] == "llm"
    assert "9123456789" in out["draft"] and "bit.ly/sbi-kyc" in out["draft"]
    assert "today morning" in out["draft"]


@pytest.mark.parametrize("msg,link", [
    ("update at bit.ly/sbi-kyc now", "bit.ly/sbi-kyc"),
    ("join t.me/earn_daily today", "t.me/earn_daily"),
    ("login at sbi-kyc-update.xyz/login.", "sbi-kyc-update.xyz/login"),
])
def test_bare_links_are_found(msg, link):
    assert link in scam.message_identifiers(msg).urls


def test_email_and_upi_are_not_bare_links():
    ids = scam.message_identifiers("pay fraud@ybl or mail help@gmail.com")
    assert ids.urls == []
