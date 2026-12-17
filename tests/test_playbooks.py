"""C8 playbook tests: coverage of all 29 labels, citations, conditions, safety rules."""

import json
import shutil
from pathlib import Path

import pytest

from app.schemas.facts import TextFacts
from app.schemas.playbook import PHASE_ORDER
from app.services import playbooks as P
from app.taxonomy import LABEL_IDS

PB = P.load()

FINANCIAL_AUTHORITIES = ("Reserve Bank of India", "National Payments Corporation of India",
                         "Securities and Exchange Board of India")
NON_FINANCIAL = [
    "social_media_crime/bullying_stalking_sexting", "social_media_crime/provocative_speech",
    "social_media_crime/fake_profile", "hacking/website_defacement", "cyber_terrorism/general",
    "cyber_trafficking/general", "sexually_obscene_material/general", "csam/general",
    "rape_gang_rape_content/general", "ransomware/general",
]
NO_COPIES = ["csam/general", "rape_gang_rape_content/general", "sexually_obscene_material/general"]


# --- coverage: zero uncited actions, no label left without steps -------------
@pytest.mark.parametrize("label", LABEL_IDS)
def test_every_label_has_definite_steps_for_both_audiences(label):
    for aud in ("citizen", "cyber_cell"):
        steps = P.select(label, None, aud, PB)
        assert any(not s.conditional for s in steps), f"{label}: no definite {aud} step"


@pytest.mark.parametrize("label", LABEL_IDS)
def test_every_selected_step_is_fully_cited(label):
    for steps in P.plan(label, None, PB).values():
        for s in steps:
            assert s.url.startswith("https://")
            assert s.authority and s.source_title and s.cite


def test_every_source_is_used_and_checked():
    # a source is cited by a playbook step or by passages of the RAG knowledge base
    manifest = Path(__file__).resolve().parents[1] / "knowledge" / "manifest.json"
    used = {s.source for s in PB.steps}
    used |= {d["source"] for d in json.loads(manifest.read_text(encoding="utf-8"))["documents"]}
    assert set(PB.sources) == used, f"unused sources: {set(PB.sources) - used}"
    for key, src in PB.sources.items():
        assert src.verified_on >= "2026-12-01", key


def test_step_ids_are_prefixed_by_audience():
    for s in PB.steps:
        assert s.id.startswith("CIT-" if s.audience == "citizen" else "CC-"), s.id


# --- the Phase 1 bugs this replaces ------------------------------------------
@pytest.mark.parametrize("label", NON_FINANCIAL)
def test_no_bank_steps_when_no_money_was_lost(label):
    facts = TextFacts(money_lost=False)
    for steps in P.plan(label, facts, PB).values():
        for s in steps:
            if s.authority in FINANCIAL_AUTHORITIES:
                # only allowed if switched on by a method the facts do not rule out
                assert s.conditional, f"{label}: definite money step {s.id}"


def test_money_condition_three_states():
    label = "social_media_crime/job_fraud"
    ids = lambda f: {s.id: s for s in P.select(label, f, "citizen", PB)}
    assert "CIT-FIN-01" not in ids(TextFacts(money_lost=False))
    yes = ids(TextFacts(money_lost=True))["CIT-FIN-01"]
    assert not yes.conditional
    unknown = ids(TextFacts())["CIT-FIN-01"]
    assert unknown.conditional and "lost money" in unknown.condition


def test_method_condition():
    label = "financial_fraud/vishing"
    get = lambda f: {s.id: s for s in P.select(label, f, "citizen", PB)}
    assert get(TextFacts())["CIT-FIN-09"].conditional                       # not mentioned
    assert not get(TextFacts(methods=["remote_access_app"]))["CIT-FIN-09"].conditional
    assert "CIT-FIN-09" not in get(TextFacts(methods=["otp_shared"]))       # other method


def test_financial_labels_get_golden_hour_first():
    for label in [l for l in LABEL_IDS if l.startswith("financial_fraud/")]:
        first = P.select(label, None, "citizen", PB)[0]
        assert first.id == "CIT-FIN-01", label


# --- safety rules for sexual content -------------------------------------------
@pytest.mark.parametrize("label", NO_COPIES)
def test_no_keep_screenshots_advice_for_csam_like_content(label):
    ids = [s.id for s in P.select(label, None, "citizen", PB)]
    assert "CIT-ALL-02" not in ids          # generic "keep screenshots"
    assert "CIT-SEX-02" in ids              # "do not download, screenshot, forward"


def test_sexual_content_uses_women_child_reporting_path():
    for label in NO_COPIES + ["sexually_explicit_act/general"]:
        ids = [s.id for s in P.select(label, None, "citizen", PB)]
        assert "CIT-SEX-01" in ids and "CIT-ALL-01" not in ids


# --- ordering and API ---------------------------------------------------------
@pytest.mark.parametrize("label", LABEL_IDS)
def test_steps_are_ordered_by_phase(label):
    for steps in P.plan(label, TextFacts(money_lost=True), PB).values():
        phases = [PHASE_ORDER[s.phase] for s in steps]
        assert phases == sorted(phases)


def test_unknown_label_rejected():
    with pytest.raises(ValueError):
        P.select("financial_fraud/nope", None, "citizen", PB)


def test_pattern_matching():
    assert P.pattern_matches("*", "csam/general")
    assert P.pattern_matches("hacking/*", "hacking/email_hacking")
    assert not P.pattern_matches("hacking/*", "ransomware/general")
    assert P.pattern_matches("financial_fraud/upi", "financial_fraud/upi")


# --- loader validation ------------------------------------------------------------
def _copy_dir(tmp_path):
    d = tmp_path / "pb"
    shutil.copytree(P.PLAYBOOK_DIR, d)
    return d


def _mutate(path, fn):
    data = json.loads(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_loader_rejects_unknown_label(tmp_path):
    d = _copy_dir(tmp_path)
    _mutate(d / "common.json", lambda x: x["steps"][0]["match"][0].update(labels=["upi"]))
    with pytest.raises(ValueError, match="unknown label pattern"):
        P.load(d)


def test_loader_rejects_unknown_source(tmp_path):
    d = _copy_dir(tmp_path)
    _mutate(d / "common.json", lambda x: x["steps"][0].update(source="blog_post"))
    with pytest.raises(ValueError, match="unknown source"):
        P.load(d)


def test_loader_rejects_duplicate_ids(tmp_path):
    d = _copy_dir(tmp_path)
    _mutate(d / "common.json", lambda x: x["steps"].append(dict(x["steps"][0])))
    with pytest.raises(ValueError, match="duplicate step id"):
        P.load(d)


def test_loader_rejects_http_source(tmp_path):
    d = _copy_dir(tmp_path)
    _mutate(d / "sources.json", lambda x: x["sources"]["ncrp"].update(url="http://cybercrime.gov.in/"))
    with pytest.raises(ValueError, match="https"):
        P.load(d)
