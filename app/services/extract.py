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
  * contact_channel, every method and every action_taken are kept only if a
    matching word is in the text (CHANNEL_WORDS, METHOD_WORDS, ACTION_WORDS)
  * money_lost=true needs a loss word (debited, paid, kat gaye...), false needs
    an explicit "no loss" phrase; otherwise it becomes null (unknown)

Why (eval 2026-12-09, 100 silver-labelled VAL rows, llama3.2): without these,
the model listed 308 methods where 94 were stated, 145 actions where 10 were
stated, never left contact_channel empty, and said money_lost=true for 32 of
47 complaints that do not say so. 98/100 forms had an unsupported fact.
A dropped fact becomes UNKNOWN, which the playbooks show as a conditional
step, so a wrong deletion costs clarity, while a wrong fact can hide a step.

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
Most complaints describe only one or two methods. actions_taken lists only steps the victim
says they ALREADY took (usually none). money_lost is true only if money was actually paid or
taken, not just demanded.

Fields:
{field_guide()}

Answer in JSON with exactly these fields."""


# words a small model returns as a "platform" that name nothing specific
GENERIC_WORDS = {"bank", "app", "apps", "website", "site", "account", "upi", "wallet", "card",
                 "social media", "online", "internet", "phone", "mobile", "email", "mail", "link",
                 "whatsapp group", "customer care"}

# A "platform" made ONLY of these words names no bank / app / site ("unknown number",
# "bank account", "pan card", "laptop", "many websites"), so it is dropped.
GENERIC_TOKENS = {"bank", "banks", "app", "apps", "application", "website", "websites", "site", "account",
                  "accounts", "upi", "wallet", "card", "cards", "social", "media", "online", "internet",
                  "phone", "mobile", "email", "mail", "link", "group", "customer", "care", "number",
                  "unknown", "call", "laptop", "computer", "device", "aadhaar", "aadhar", "adhaar",
                  "adhar", "pan", "id", "file", "preparation", "international", "many", "some", "fake",
                  "my", "the", "a", "credit", "debit", "atm", "sim", "data", "contact", "list"}


def is_platform_name(name: str) -> bool:
    words = re.findall(r"[a-z0-9]+", name.lower())
    return bool(words) and not all(w in GENERIC_TOKENS for w in words)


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


# Evidence words per value. English + common Hinglish + the misspellings seen in
# NCRP complaints. A value whose pattern finds nothing in the text is dropped.
CHANNEL_WORDS = {
    "phone_call": r"call|phone|rang|dial|landline",
    "sms": r"\bsms\b|text\s*message|\bmsg|message|massage|masseg",
    "whatsapp": r"whats\s*app|watsapp|watsup|whatapp",
    "social_media": r"instagram|\binsta\b|facebook|face\s*book|\bfb\b|telegram|snapchat|twitter"
                    r"|you\s*tube|mi\s*chat|social|linkedin|sharechat|dating|matrimon",
    "email": r"e-?mail|gmail|\bmail\b",
    "website_or_app": r"website|\bsite\b|\bapps?\b|application|link|online|google|play\s*store"
                      r"|\bads?\b|advertis|notification|olx|portal",
    "in_person": r"in person|\bmet\b|visited|came to (my|our)|office|ghar",
    "other": r"letter|courier|\bpost\b|parcel",
}

METHOD_WORDS = {
    "otp_shared": r"\botp\b|o\.t\.p|\bpin\b|one\s*time\s*password|verification\s*code",
    "card_details_shared": r"\bcvv\b|card\s*(no|number|details?)|expiry|atm\s*card|bank\s*details",
    "link_clicked": r"link|click|\burl\b|http|www",
    "remote_access_app": r"any\s*desk|anidesk|team\s*viewer|quick\s*support|screen\s*shar|remote"
                         r"|rust\s*desk|airdroid",
    "qr_code_or_collect": r"\bqr\b|scan|collect\s*request|accept\w*\s.{0,30}request"
                          r"|request.{0,30}accept|approve",
    "fake_kyc_update": r"kyc|(sim|account|card|document).{0,25}(block|expir|suspend|deactivat|update)"
                       r"|(block|expir|suspend|deactivat).{0,25}(sim|account|card)",
    "fake_customer_care": r"customer\s*(care|service|support)|help\s*line|toll\s*free"
                          r"|support\s*(no|number)",
    "impersonation": r"claim|pretend|pos(ing|ed) as|fake|impersonat|in the name of|\bas (a|an)\b"
                     r"|\bbola\b|officer|police|army|cisf|customs|\bcbi\b|\brbi\b|relative|friend"
                     r"|father|boss|principal|agent|executive|employee|from (the )?\w+ bank",
    "job_or_task_offer": r"\bjob|naukri|\btask|part\s*time|work\s*from\s*home|data\s*entry"
                         r"|registration|salary|hiring|vacancy|\breview|like.{0,20}earn",
    "investment_or_trading": r"invest|trading|\btrade|stock|share\s*market|crypto|bitcoin|usdt"
                             r"|return|profit|doubl|mining|scheme|\bipo\b|\bido\b|interest",
    "loan_app": r"\bloan|lend|recovery|\bemi\b|borrow|cash\s*advance|instant\s*cash|karz|udhar",
    "sextortion": r"nude|naked|\bsex|video\s*call|private\s*(part|photo|pic|video)|intimate"
                  r"|obscene|viral|strip|blackmail|morph",
    "account_hacked": r"hack|compromis|taken\s*over|unauthori[sz]ed|password|log\s*in|login",
    "sim_swap": r"\bsim\b|e-?sim",
    "online_purchase": r"order|purchas|bought|\bbuy|deliver|product|shopping|refund|seller"
                       r"|\bsell|\bsale|olx|flipkart|amazon|meesho|booked|ticket",
}

ACTION_WORDS = {
    "contacted_bank": r"(call|contact|inform|told|approach|visit|complain|escalat|report|went)\w*"
                      r"\s.{0,25}\b(bank|branch)|\b(bank|branch)\b.{0,20}(ko|se)\s*(call|bataya|baat)",
    "blocked_card_or_account": r"\bblocked\b.{0,25}\b(card|account|a/?c|upi)\b"
                               r"|(card|account)\s*(ko\s*)?block\s*(kar|kara|kiya)|hotlist|freez",
    "called_1930": r"1930|cyber\s*(crime\s*)?help\s*line|national\s*help\s*line",
    "police_complaint": r"\bfir\b|police\s*station|police\s*complaint|complain\w*\s.{0,20}police"
                        r"|thana|cyber\s*cell|already\s*(complain|report)|complaint\s*(earlier|before)"
                        r"|earlier.{0,20}complain|riport",
    "reported_to_platform": r"(report|complain|contact|wrote|mail|told|ask)\w*\s.{0,30}"
                            r"(support|team|help\s*line|customer\s*care|platform)",
}

MONEY_LOST_WORDS = re.compile(
    r"debit|deduct|\bkat\b|kat\s*gay|\bcut\b|\blost\b|\bloss\b|\bpaid\b|transferr|\bsent\b|\bgave\b"
    r"|bheje|bhej\s*diy|de\s*diy|\bdiye\b|dalwa|withdrawn|loot|stolen|took\s*(my\s*)?money"
    r"|money\s*(was\s*)?(gone|taken)|hold\s*reverse|refund|charged|scammed|duped|froud\s*amount"
    r"|fraud\s*amount|total\s*amount", re.I)
NO_LOSS_WORDS = re.compile(
    r"no money (was )?(lost|taken|debited)|not lost any|didn.?t (pay|lose|send)|did not (pay|lose|send)"
    r"|before sending|not paid|haven.?t paid|nahi (diya|gaya|kata|bheja)|paise nahi gaye", re.I)


def _supported(values: list[str], words: dict[str, str], lowered: str) -> list[str]:
    return [v for v in dict.fromkeys(values) if re.search(words[v], lowered)]


def ground(facts: TextFacts, text: str, ids: Identifiers) -> TextFacts:
    """Drop or add facts using only what is verifiable in the text itself."""
    lowered = text.lower()
    platforms = [p for p in dict.fromkeys(p.strip() for p in facts.platforms)
                 if len(p) >= 2 and p.lower() in lowered and p.lower() not in GENERIC_WORDS
                 and is_platform_name(p)]
    recency = facts.recency if TIME_WORDS.search(text) else None

    channel = facts.contact_channel
    if channel is not None and not re.search(CHANNEL_WORDS[channel], lowered):
        channel = None

    money_lost = facts.money_lost
    if money_lost is True and not MONEY_LOST_WORDS.search(text):
        money_lost = None
    elif money_lost is False and not NO_LOSS_WORDS.search(text):
        money_lost = None

    kinds = [k for k in dict.fromkeys(facts.suspect_identifiers_mentioned)
             if re.search(KIND_WORDS[k], lowered)]
    for kind, found in [("phone_number", ids.phones), ("upi_id", ids.upi_ids),
                        ("email_address", ids.emails), ("website_or_url", ids.urls),
                        ("bank_account", ids.bank_accounts)]:
        if found and kind not in kinds:
            kinds.append(kind)

    return facts.model_copy(update={
        "contact_channel": channel,
        "money_lost": money_lost,
        "platforms": platforms,
        "recency": recency,
        "methods": _supported(facts.methods, METHOD_WORDS, lowered),
        "actions_taken": _supported(facts.actions_taken, ACTION_WORDS, lowered),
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
