"""API layer with the pipeline stubbed out (no Ollama, no index)."""

import pytest
from fastapi.testclient import TestClient

import app.main as main


@pytest.fixture
def client(monkeypatch, tmp_path):
    from app import config
    monkeypatch.setattr(config, "CASES_FILE", str(tmp_path / "cases.jsonl"))
    monkeypatch.setattr(main, "_run", lambda text, intent=None: {
        "intent": intent or "complaint", "echo": text, "clean_text": text,
        "identifiers": {"phones": ["9876543210"] if "98765" in text else []}})
    return TestClient(main.app)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_taxonomy(client):
    assert len(client.get("/api/v1/taxonomy").json()["labels"]) == 29


def test_analyze_form_text(client):
    r = client.post("/api/v1/analyze", data={"query": "money debited"})
    assert r.status_code == 200 and r.json()["echo"] == "money debited"


def test_analyze_json(client):
    assert client.post("/api/v1/analyze/json", json={"text": "hi"}).json()["echo"] == "hi"


def test_analyze_empty_is_400(client):
    assert client.post("/api/v1/analyze", data={}).status_code == 400
    assert client.post("/api/v1/analyze/json", json={"text": ""}).status_code == 422


def test_non_image_upload_is_415(client):
    r = client.post("/api/v1/analyze", files={"file": ("a.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 415


def test_complaint_is_saved_and_linked_by_identifier(client):
    a = client.post("/api/v1/analyze/json", json={"text": "fraud call from 9876543210 took money"}).json()
    b = client.post("/api/v1/analyze/json", json={"text": "different story, caller 9876543210"}).json()
    assert a["case_id"] and b["case_id"] != a["case_id"]
    link = b["linked_cases"][0]
    assert link["id"] == a["case_id"] and link["reason"].startswith("shared identifier")
    again = client.get(f"/api/v1/cases/{a['case_id']}/linked").json()["linked_cases"]
    assert again[0]["id"] == b["case_id"]
    assert len(client.get("/api/v1/cases").json()["cases"]) == 2


def test_forced_intent_only_complaint(client):
    r = client.post("/api/v1/analyze/json", json={"text": "x", "intent": "complaint"})
    assert r.status_code == 200 and r.json()["intent"] == "complaint"
    assert client.post("/api/v1/analyze/json", json={"text": "x", "intent": "help_question"}).status_code == 400


def test_scam_convert_no_engagement_saves_scam_report(client):
    r = client.post("/api/v1/scam/convert", json={"message": "KYC blocked, call 9876543210", "answers": {}}).json()
    assert r["action"] == "report_only" and r["case_id"]
    assert any(s["id"] == "CIT-FIN-07" for s in r["steps"])
    assert client.get("/api/v1/cases?kind=scam_report").json()["cases"][0]["id"] == r["case_id"]


def test_scam_convert_engaged_returns_draft(client, monkeypatch):
    from app.services import scam
    monkeypatch.setattr(scam, "chat_json", lambda *a, **k: (_ for _ in ()).throw(scam.LLMError("down")))
    r = client.post("/api/v1/scam/convert", json={
        "message": "Your KYC expires today click bit.ly/x",
        "answers": {"clicked_link": True, "paid_money": True, "amount": "Rs 5000", "when": "today"}}).json()
    assert r["action"] == "draft" and "Rs 5000" in r["draft"] and "today" in r["draft"]
    assert "case_id" not in r   # nothing is filed until the user confirms the draft
