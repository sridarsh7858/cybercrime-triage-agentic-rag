"""Scam check: "I got this message / call / offer, is it a scam?"

The TF-IDF classifier is NOT used here: it was trained on stories told after a
loss, it has no "not a scam" class, and its labels are payment channels, not
scam types. Instead, three cheap and explainable parts:

  1. warning_signs(text)   regex rules for the classic red flags (urgency, OTP
                           request, link, payment demand, fake authority...).
  2. match_patterns(text)  RAG: BM25 over app/data/scam_patterns.json, a small
                           library of known scam patterns (digital arrest, fake
                           KYC, task scam...). Returns the best matches.
  3. advice                each pattern points at citizen steps in the playbooks,
                           so every action shown is an official, cited step.

Then the follow-up: did the user engage (click, share OTP, pay, install an app)?
  no   -> report the message on Chakshu, keep evidence; saved as a scam report
  yes  -> offer to file a complaint: draft_complaint() writes a first-person
          draft from ONLY the message and the user's answers; the user edits and
          confirms it, then it goes through the normal complaint branch.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

from app.schemas.playbook import SelectedStep
from app.services import playbooks as pb_mod
from app.services.llm import LLMError, chat_json
from app.services.retrieve import STOPWORDS

PATTERNS_FILE = Path(__file__).resolve().parents[1] / "data" / "scam_patterns.json"

# --------------------------------------------------------------------------- #
# 1. Warning signs (rules)
# --------------------------------------------------------------------------- #
# (id, what the user sees, regex). Descriptions explain the red flag; they are
# not action steps (actions only come from the playbooks).
SIGNS: list[tuple[str, str, re.Pattern]] = [
    ("urgency", "Creates panic or a deadline (blocked today, last chance, connection cut tonight)",
     re.compile(r"\b(urgent|immediately|within \d+ ?(hours?|hrs?|minutes?|mins?)|today|tonight|"
                r"last (chance|date|warning)|expir(e|es|ed|ing)|will be (blocked|suspended|"
                r"deactivated|disconnected|cut|closed)|block(ed)? ho (jayega|jaega)|band ho jayega|"
                r"turant|abhi)\b", re.I)),
    ("asks_secret", "Asks for an OTP, PIN, CVV, password or card number (no genuine bank or agency asks for these)",
     re.compile(r"\b(otp|one time password|upi pin|atm pin|\bpin\b|cvv|password|card (number|details)|"
                r"expiry date|netbanking (id|login))\b", re.I)),
    ("link", "Contains a link to click (often shortened or look-alike)",
     re.compile(r"(https?://|www\.|\bbit\.ly|\btinyurl|\bclick (here|the link|on)|\blink\b|\.apk\b)", re.I)),
    ("payment_demand", "Asks you to pay a fee, charge, deposit or 'verification' amount first",
     re.compile(r"\b(pay|payment|transfer|deposit|send money|processing fee|registration fee|"
                r"charges?|fine|penalty|security amount|verification amount|recharge|paise bhejo|"
                r"scan (the |this )?qr|collect request)\b", re.I)),
    ("authority", "Claims to be police, CBI, customs, a court, RBI, TRAI or another authority",
     re.compile(r"\b(police|cbi|ncb|customs|enforcement directorate|\bed\b officer|court|judge|"
                r"arrest|warrant|rbi|trai|income tax|cyber cell|crime branch|narcotics|"
                r"digital arrest|fir)\b", re.I)),
    ("too_good", "Promises a prize, lottery, cashback, job income or guaranteed / double returns",
     re.compile(r"\b(lottery|lucky draw|winner|won|prize|reward|cashback|kbc|guaranteed|"
                r"double (your )?money|high returns?|daily (income|profit)|earn (rs|₹|\d)|"
                r"per day|part[- ]time|work from home|like (and|&) earn|task)\b", re.I)),
    ("remote_app", "Asks you to install an app or share your screen (AnyDesk, TeamViewer, APK file)",
     re.compile(r"\b(anydesk|teamviewer|quick ?support|rustdesk|screen ?shar\w*|install (this|the|an)? ?app|"
                r"download (this|the) app|apk)\b", re.I)),
    ("kyc", "Says your KYC, PAN, Aadhaar or SIM must be updated or verified",
     re.compile(r"\b(kyc|pan (card )?(update|link)|aadhaar (update|link|verification)|"
                r"sim (will be )?(blocked|deactivated)|re-?kyc)\b", re.I)),
    ("secrecy", "Tells you to keep it secret or stay on the call",
     re.compile(r"\b(do not|don't|dont) (tell|inform|disconnect|share this with)|keep (it|this) "
                r"(secret|confidential)|kisi ko mat (batana|bolo)\b", re.I)),
    ("threat", "Threatens arrest, legal action, leaking photos or harm",
     re.compile(r"\b(legal action|case (will be )?(filed|registered)|jail|viral|leak (your|ur)|"
                r"morphed|expose|blackmail|consequences)\b", re.I)),
]


def warning_signs(text: str) -> list[dict]:
    return [{"id": sid, "text": desc} for sid, desc, rx in SIGNS if rx.search(text or "")]


# --------------------------------------------------------------------------- #
# 2. Pattern library (RAG)
# --------------------------------------------------------------------------- #
def tokenize(text: str) -> list[str]:
    words = re.sub(r"[^\w\s]", " ", (text or "").lower()).split()
    return [w for w in words if w not in STOPWORDS and len(w) > 1 and not w.isdigit()]


@lru_cache(maxsize=1)
def _library():
    import bm25s
    data = json.loads(PATTERNS_FILE.read_text(encoding="utf-8"))
    patterns = data["patterns"]
    pb = pb_mod.default()
    known = {s.id for s in pb.steps}
    for p in patterns:  # fail loudly on a typo: advice must exist in the playbooks
        missing = [sid for sid in p["advice_steps"] if sid not in known]
        if missing:
            raise ValueError(f"scam pattern {p['id']}: unknown playbook steps {missing}")
        if p.get("source") and p["source"] not in pb.sources:
            raise ValueError(f"scam pattern {p['id']}: unknown source {p['source']}")
    docs = [tokenize(f"{p['name']} {p['description']} {p['phrases']}") for p in patterns]
    retriever = bm25s.BM25()
    retriever.index(docs, show_progress=False)
    return retriever, patterns, [set(d) for d in docs]


def match_patterns(text: str, k: int = 2, min_overlap: int = 2) -> list[dict]:
    """Top-k known scam patterns for the text. A match needs >= min_overlap
    distinct shared words, so a vague message returns [] instead of a guess."""
    retriever, patterns, vocab = _library()
    q = [t for t in tokenize(text) if t in retriever.vocab_dict]
    if not q:
        return []
    idx, scores = retriever.retrieve([q], k=min(k + 2, len(patterns)), show_progress=False)
    out = []
    for i, sc in zip(idx[0], scores[0]):
        p = patterns[int(i)]
        shared = sorted(set(q) & vocab[int(i)])
        if sc <= 0 or len(shared) < min_overlap:
            continue
        out.append({"id": p["id"], "name": p["name"], "description": p["description"],
                    "score": round(float(sc), 2), "matched_words": shared[:8],
                    "advice_steps": p["advice_steps"], "source": p.get("source")})
    return out[:k]


# --------------------------------------------------------------------------- #
# 3. Advice = cited playbook steps
# --------------------------------------------------------------------------- #
def steps_by_id(ids: list[str]) -> list[dict]:
    pb = pb_mod.default()
    by_id = {s.id: s for s in pb.steps}
    out, seen = [], set()
    for sid in ids:
        if sid in seen or sid not in by_id:
            continue
        seen.add(sid)
        s, src = by_id[sid], pb.sources[by_id[sid].source]
        out.append(SelectedStep(
            id=s.id, audience=s.audience, phase=s.phase, priority=s.priority, text=s.text,
            conditional=False, condition=None, authority=src.authority,
            source_title=src.title, cite=s.cite, url=src.url).model_dump())
    return out


FOLLOWUP_QUESTIONS = [
    {"id": "clicked_link", "text": "Did you click a link or open a file from it?"},
    {"id": "shared_details", "text": "Did you share an OTP, PIN, password or card details?"},
    {"id": "paid_money", "text": "Did you pay or transfer any money, or did money leave your account?"},
    {"id": "installed_app", "text": "Did you install an app or share your screen?"},
    {"id": "shared_documents", "text": "Did you share Aadhaar, PAN, photos or other documents?"},
]


def check(text: str) -> dict:
    signs = warning_signs(text)
    patterns = match_patterns(text)
    n = len(signs)
    if n >= 2 or (n >= 1 and patterns):
        verdict = "likely_scam"
        message = ("This has the warning signs of a known scam. Do not click, pay, reply or share "
                   "any OTP or PIN.")
    elif n == 1 or patterns:
        verdict = "suspicious"
        message = ("This looks suspicious. Do not share an OTP, PIN or pay anything until you have "
                   "checked it through the official website or number of the bank or agency.")
    else:
        verdict = "no_clear_signs"
        message = ("No known warning signs were found. That does not prove it is safe: never share "
                   "an OTP, PIN or password, and verify through official channels.")
    advice_ids: list[str] = []
    for p in patterns:
        advice_ids += p["advice_steps"]
    if verdict != "no_clear_signs":
        advice_ids += ["CIT-FIN-07"]  # report the message on Chakshu
    pb = pb_mod.default()
    sources = []
    for p in patterns:
        if p.get("source"):
            src = pb.sources[p["source"]]
            sources.append({"pattern": p["id"], "authority": src.authority, "title": src.title,
                            "url": src.url})
    return {"verdict": verdict, "message": message, "signs": signs, "patterns": patterns,
            "pattern_sources": sources, "steps": steps_by_id(advice_ids),
            "followup_questions": FOLLOWUP_QUESTIONS}


# --------------------------------------------------------------------------- #
# 4. Scam check -> complaint
# --------------------------------------------------------------------------- #
class ScamAnswers(BaseModel):
    clicked_link: bool = False
    shared_details: bool = False
    paid_money: bool = False
    installed_app: bool = False
    shared_documents: bool = False
    amount: str | None = Field(None, max_length=60, description="as the user typed it, e.g. 'Rs 5000'")
    when: str | None = Field(None, max_length=60, description="e.g. 'today 3 pm', 'yesterday'")
    details: str | None = Field(None, max_length=1500, description="anything else the user adds")

    def engaged(self) -> bool:
        return any((self.clicked_link, self.shared_details, self.paid_money, self.installed_app,
                    self.shared_documents))


def answer_lines(a: ScamAnswers) -> list[str]:
    lines = []
    if a.clicked_link:
        lines.append("I clicked the link / opened the file in it.")
    if a.shared_details:
        lines.append("I shared my OTP / PIN / password / card details.")
    if a.installed_app:
        lines.append("I installed the app they asked for / shared my screen.")
    if a.shared_documents:
        lines.append("I shared my documents (Aadhaar / PAN / photos).")
    if a.paid_money:
        amt = f" {a.amount.strip()}" if a.amount and a.amount.strip() else ""
        lines.append(f"I lost money: I paid / money was debited{amt}.")
    if a.when and a.when.strip():
        lines.append(f"This happened {a.when.strip()}.")
    if a.details and a.details.strip():
        lines.append(a.details.strip())
    return lines


def template_draft(message: str, a: ScamAnswers) -> str:
    msg = " ".join((message or "").split())
    return (f"I received this message / call: \"{msg}\". " + " ".join(answer_lines(a))).strip()


DRAFT_SYSTEM = """You help a cybercrime victim in India write their complaint in the first person ("I ...").
You get the scam message they received and their answers about what they did.
Write 3-6 plain sentences: how they were contacted and what the message said, what they did, and what they lost.
STRICT RULES: use ONLY facts from the message and the answers. Never invent names, numbers, amounts, dates,
banks, apps or actions. Copy any number exactly as given. Do not give advice.
Answer in JSON with the key complaint."""


class Draft(BaseModel):
    complaint: str = Field(description="first-person complaint, 3-6 sentences, facts given only")


def _digits(s: str) -> set[str]:
    return set(re.findall(r"\d+", s or ""))


def draft_complaint(message: str, answers: ScamAnswers, *, llm=None) -> dict:
    """LLM draft with a grounding guard; falls back to a fixed template.

    Guard: every number in the draft must appear in the message or the answers,
    and the draft must say money was lost if (and only if) the user said so.
    """
    llm = llm or chat_json
    template = template_draft(message, answers)
    user = (f"Scam message:\n<<<\n{message.strip()[:2000]}\n>>>\n\nWhat the victim did:\n- "
            + "\n- ".join(answer_lines(answers)))
    try:
        d = llm(DRAFT_SYSTEM, user, Draft, max_tokens=350).complaint.strip()
    except LLMError as e:
        return {"draft": template, "source": "template", "error": str(e)}
    allowed = _digits(message) | _digits(user)
    invented = _digits(d) - allowed
    says_loss = bool(re.search(r"\b(lost|paid|debited|deducted|transferred|sent)\b", d, re.I))
    if not d or invented or (answers.paid_money and not says_loss) or len(d) > 3000:
        why = (f"invented numbers {sorted(invented)}" if invented else
               "money loss missing" if answers.paid_money and not says_loss else "empty/too long")
        return {"draft": template, "source": "template", "error": f"LLM draft rejected: {why}"}
    return {"draft": _keep_evidence(d, message, answers), "source": "llm"}


# Scam messages often carry bare links ("bit.ly/x", "t.me/abc", "sbi-kyc.xyz/login") that
# identifiers.URL (needs http:// or www.) does not catch.
BARE_LINK = re.compile(r"(?<![@\w.])(?:[a-z0-9-]+\.)+(?:ly|me|gl|in|com|co|xyz|link|io|net|org|"
                       r"info|top|site|online|app|cc|tk|ml|ga|cf|gq)(?:/[^\s<>\"')]*)?(?![\w@])", re.I)


def message_identifiers(message: str):
    """identifiers.extract_identifiers + bare links (scam messages only)."""
    from app.services.identifiers import extract_identifiers
    ids = extract_identifiers(message)
    known = " ".join(ids.urls + ids.emails + ids.upi_ids).lower()
    for m in BARE_LINK.findall(message or ""):
        link = m.rstrip(".,;:")
        if link.lower() not in known and link not in ids.urls:
            ids.urls.append(link)
    return ids


def _keep_evidence(draft: str, message: str, a: ScamAnswers) -> str:
    """The LLM may drop the suspect's number or link; the cyber cell needs them.
    Re-add (deterministically) any identifier or time the draft lost."""
    ids = message_identifiers(message)
    values = [*ids.phones, *ids.upi_ids, *ids.urls, *ids.emails, *ids.bank_accounts]
    low = draft.lower()
    missing = [v for v in values if v.lower() not in low]
    extra = []
    if a.when and a.when.strip() and a.when.strip().lower() not in low:
        extra.append(f"This happened {a.when.strip()}.")
    if missing:
        extra.append("Details from the message: " + ", ".join(missing) + ".")
    return " ".join([draft, *extra])


def convert(message: str, answers: ScamAnswers, *, llm=None) -> dict:
    """What happens after the follow-up questions."""
    if not answers.engaged():
        return {"action": "report_only",
                "message": ("Good: since you did not click, share or pay, no crime has happened to you. "
                            "Do not respond to it. Report the message so the number can be blocked, "
                            "and keep a screenshot."),
                "steps": steps_by_id(["CIT-FIN-07", "CIT-ALL-02"])}
    out = draft_complaint(message, answers, llm=llm)
    urgent = steps_by_id(["CIT-FIN-01", "CIT-FIN-02"] if answers.paid_money or answers.shared_details
                         else ["CIT-FIN-09"] if answers.installed_app else [])
    return {"action": "draft",
            "message": ("Because you engaged with it, this should be filed as a complaint. We drafted "
                        "it from your answers only: check it, correct anything wrong, then file it."),
            "steps": urgent, **out}
