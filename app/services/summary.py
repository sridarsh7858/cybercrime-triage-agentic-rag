"""C9 (lite): officer summary + priority score, by RULES, no LLM.

Priority 1 (low) .. 5 (critical). Every point added is recorded as a reason, so
the officer can see why a case is ranked where it is (no black box):

  base by crime type
    5  CSAM, rape/gang-rape content, cyber terrorism, cyber trafficking
    4  sexually explicit act (sextortion risk), ransomware
    3  financial fraud, crypto, bullying/stalking, hacking, other categories
    2  catch-all "other cyber crime"
  +1  money lost (explicitly)
  +1  happened today/yesterday AND money lost -> "golden hour": funds can still be frozen
  +1  sextortion / impersonation of police ("digital arrest") methods
  capped at 5.

officer_note() adds the LLM part (2-sentence summary + questions to ask the
victim, never actions); the score stays rule-based so it is explainable and testable.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app import taxonomy
from app.schemas.facts import FactForm
from app.services.llm import LLMError, chat_json

CRITICAL = {"csam", "rape_gang_rape_content", "cyber_terrorism", "cyber_trafficking"}
HIGH = {"sexually_explicit_act", "ransomware"}


def priority(label: str, form: FactForm | None) -> tuple[int, list[str]]:
    cat = taxonomy.cat_of(label)
    if cat in CRITICAL:
        score, why = 5, [f"{cat}: critical crime type"]
    elif cat in HIGH:
        score, why = 4, [f"{cat}: high-risk crime type"]
    elif label == taxonomy.CATCH_ALL:
        score, why = 2, ["unspecific crime type"]
    else:
        score, why = 3, [f"{cat}"]
    if form is not None:
        f = form.text
        if f.money_lost:
            score += 1
            why.append("money lost")
            if f.recency == "today_or_yesterday":
                score += 1
                why.append("golden hour: lost today/yesterday, funds may still be frozen")
        risky = {"sextortion", "impersonation"} & set(f.methods)
        if risky:
            score += 1
            why.append("method: " + ", ".join(sorted(risky)))
    return min(score, 5), why


def headline(label: str, form: FactForm | None) -> str:
    parts = [taxonomy.LABELS.get(label, label).split(":")[0].rstrip(".")]
    if form is not None:
        f, ids = form.text, form.identifiers
        if f.money_lost:
            amt = f" (Rs {sum(ids.amounts_inr):,.0f})" if ids.amounts_inr else ""
            parts.append(f"money lost{amt}")
        elif f.money_lost is False:
            parts.append("no money lost")
        if f.contact_channel:
            parts.append(f"first contact: {f.contact_channel.replace('_', ' ')}")
        if f.methods:
            parts.append("method: " + ", ".join(m.replace("_", " ") for m in f.methods))
        if f.recency:
            parts.append(f"when: {f.recency.replace('_', ' ')}")
        n_ids = sum(len(getattr(ids, k)) for k in
                    ("phones", "upi_ids", "emails", "urls", "bank_accounts", "transaction_refs"))
        if n_ids:
            parts.append(f"{n_ids} suspect identifier(s) found")
    return "; ".join(parts)


def summarise_understanding(label: str, u: dict, identifiers: dict | None = None) -> dict:
    """Same priority rules, read from the RAG triage's LLM understanding (no fact form)."""
    cat = taxonomy.cat_of(label)
    score, why = priority(label, None)
    if u.get("money_lost") == "yes":
        score += 1
        why.append("money lost")
        if u.get("when") == "today_or_yesterday":
            score += 1
            why.append("golden hour: lost today/yesterday, funds may still be frozen")
    tactics = " ".join(u.get("tactics") or []).lower()
    if any(w in tactics for w in ("police", "cbi", "arrest", "sextort", "leak", "intimate", "nude")):
        score += 1
        why.append("method: impersonation of authorities / sextortion")
    ids = identifiers or {}
    parts = [taxonomy.LABELS.get(label, label).split(":")[0].rstrip(".")]
    if u.get("money_lost") == "yes":
        amt = ids.get("amounts_inr") or []
        parts.append("money lost" + (f" (Rs {sum(amt):,.0f})" if amt else ""))
    elif u.get("money_lost") == "no":
        parts.append("no money lost")
    if u.get("how_contacted"):
        parts.append(f"first contact: {u['how_contacted']}")
    if u.get("when") not in (None, "unknown"):
        parts.append(f"when: {u['when'].replace('_', ' ')}")
    n_ids = sum(len(ids.get(k) or []) for k in
                ("phones", "upi_ids", "emails", "urls", "bank_accounts", "transaction_refs"))
    if n_ids:
        parts.append(f"{n_ids} suspect identifier(s) found")
    return {"label": label, "category": cat, "priority": min(score, 5), "priority_reasons": why,
            "headline": "; ".join(parts)}


def summarise(label: str, form: FactForm | None) -> dict:
    score, why = priority(label, form)
    return {"label": label, "category": taxonomy.cat_of(label), "priority": score,
            "priority_reasons": why, "headline": headline(label, form)}


# --------------------------------------------------------------------------- #
# C9 full: LLM officer note (optional, falls back to the rule headline)
# --------------------------------------------------------------------------- #
NOTE_SYSTEM = """You write a short case note for a police cyber-cell officer in India.
You get a victim's complaint (Hinglish, messy, digits may be missing), its crime label and the facts already extracted.
Write:
- summary: 2 plain sentences: what happened to the victim, how the offender operated, what was lost. Use only
  information in the complaint; never invent names, amounts, dates or banks.
- missing_info: up to 3 short questions the officer should ask the victim to fill gaps that matter for the
  investigation (e.g. transaction id, date and time, the suspect's number), only if the complaint lacks them.
Do NOT give advice or action steps: the action steps come from official playbooks.
Answer in JSON with keys summary and missing_info."""


class OfficerNote(BaseModel):
    summary: str = Field(description="2 sentences, facts from the complaint only")
    missing_info: list[str] = Field(description="up to 3 questions for the victim")


def officer_note(text: str, label: str, form: FactForm | None, *, llm=chat_json) -> dict:
    facts = form.text.model_dump(exclude_none=True) if form else {}
    user = (f"Crime label: {label} ({taxonomy.LABELS.get(label, '')})\n"
            f"Extracted facts: {facts}\n\nComplaint:\n<<<\n{text}\n>>>")
    try:
        note = llm(NOTE_SYSTEM, user, OfficerNote, max_tokens=300)
        return {"summary": note.summary.strip(), "missing_info": note.missing_info[:3],
                "source": "llm"}
    except LLMError as e:
        return {"summary": headline(label, form), "missing_info": [], "source": "fallback_rules",
                "error": str(e)}
