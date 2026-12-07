"""C7 part 2: fill the fact form for one complaint.

  text facts   -> LLM (constrained to the TextFacts schema), then checked by
                  grounding rules below, which remove what the text cannot support
  identifiers  -> regex (app/services/identifiers.py), no LLM

Grounding rules (cheap guards against a small model's guesses):
  * a platform name is kept only if it literally appears in the complaint
    (and is not a generic word like "bank" or "app")
  * recency is kept only if the text has a time word (today, kal, ago, a month...)
  * an identifier kind is kept only if a matching word is in the text
  * the regex results add identifier kinds the LLM missed (if a phone number
    was found, "phone_number" is mentioned, whatever the LLM said)

If the LLM fails, the form still comes back with the regex identifiers and
empty text facts (source="regex_only"), so the pipeline never stops here.
"""

from __future__ import annotations

import re

from app.schemas.facts import FactForm, Identifiers, TextFacts
from app.services.classify import prepare_text
from app.services.identifiers import extract_identifiers
from app.services.llm import LLMError, chat_json

def field_guide(model=TextFacts) -> str:
    """Describe each field and its allowed values for the prompt, built from the
    schema itself so prompt and schema can never disagree."""
    lines = []
    for name, prop in model.model_json_schema()["properties"].items():
        options = (prop.get("items", {}).get("enum")
                   or next((a["enum"] for a in prop.get("anyOf", []) if "enum" in a), None))
        kind = "list" if prop.get("type") == "array" else "one value or null"
        allowed = f" Allowed: {', '.join(options)}." if options else ""
        if name == "money_lost":
            kind = "true / false / null"
        lines.append(f"- {name} ({kind}): {prop['description']}{allowed}")
    return "\n".join(lines)


SYSTEM = f"""You read a cybercrime complaint filed by a victim in India and fill a fact form.
The complaint may be Hinglish, misspelled and without punctuation; digits may be missing.
Fill every field that the complaint states, directly or in plain words
(e.g. "he called me" -> contact_channel phone_call; "i shared the otp" -> methods otp_shared;
"amount was debited" -> money_lost true; "yesterday" -> recency today_or_yesterday).
If the complaint does not say it, use null or an empty list. Do not guess beyond the text.

Fields:
{field_guide()}

Answer in JSON with exactly these fields."""


# words a small model returns as a "platform" that name nothing specific
GENERIC_WORDS = {"bank", "app", "apps", "website", "site", "account", "upi", "wallet", "card",
                 "social media", "online", "internet", "phone", "mobile", "email", "mail", "link",
                 "whatsapp group", "customer care"}


# A recency value needs a time word in the text (English or Hinglish), else it is a guess.
TIME_WORDS = re.compile(
    r"\b(today|yesterday|tonight|last\s+(night|week|month|year)|this\s+(morning|week|month)"
    r"|ago|days?|weeks?|months?|years?|aaj|kal|parso|din|hafte|mahine|saal"
    r"|jan(uary)?|feb(ruary)?|march|april|june|july|aug(ust)?|sept?(ember)?|oct(ober)?"
    r"|nov(ember)?|dec(ember)?|\d{1,2}[/.-]\d{1,2})\b", re.I)

# An identifier kind needs at least one of these words in the text.
KIND_WORDS = {
    "phone_number": r"number|mobile|phone|call|contact|no\b|whatsapp",
    "upi_id": r"upi|vpa|@|gpay|google\s*pay|phonepe|paytm|bhim",
    "bank_account": r"account|a/?c\b|acc\b|khata",
    "website_or_url": r"website|site|link|http|www|url|\.com|portal",
    "social_media_profile": r"profile|instagram|insta|facebook|fb\b|telegram|twitter|snapchat|id\b",
    "email_address": r"e-?mail|gmail|mail\b|@",
    "app_name": r"\bapps?\b|application|play\s*store|apk",
}


def ground(facts: TextFacts, text: str, ids: Identifiers) -> TextFacts:
    """Drop or add facts using only what is verifiable in the text itself."""
    lowered = text.lower()
    platforms = [p for p in dict.fromkeys(p.strip() for p in facts.platforms)
                 if len(p) >= 2 and p.lower() in lowered and p.lower() not in GENERIC_WORDS]
    recency = facts.recency if TIME_WORDS.search(text) else None

    kinds = [k for k in dict.fromkeys(facts.suspect_identifiers_mentioned)
             if re.search(KIND_WORDS[k], lowered)]
    for kind, found in [("phone_number", ids.phones), ("upi_id", ids.upi_ids),
                        ("email_address", ids.emails), ("website_or_url", ids.urls),
                        ("bank_account", ids.bank_accounts)]:
        if found and kind not in kinds:
            kinds.append(kind)

    return facts.model_copy(update={
        "platforms": platforms,
        "recency": recency,
        "methods": list(dict.fromkeys(facts.methods)),
        "actions_taken": list(dict.fromkeys(facts.actions_taken)),
        "suspect_identifiers_mentioned": kinds,
    })


def extract_facts(text: str, *, llm=chat_json) -> FactForm:
    ids = extract_identifiers(text)
    try:
        raw = llm(SYSTEM, f"Complaint:\n<<<\n{prepare_text(text)}\n>>>", TextFacts,
                  max_tokens=400)
        return FactForm(text=ground(raw, text, ids), identifiers=ids, source="llm")
    except LLMError:
        return FactForm(text=TextFacts(), identifiers=ids, source="regex_only")
