"""C4: reversible PII pseudonymisation, done BEFORE any text reaches an LLM.

    "Call from 9876543210, I paid ramesh@ybl. My name is Anita Sharma"
 -> "Call from [PHONE_1], I paid [UPI_1]. My name is [NAME_1]"
    token_map = {"[PHONE_1]": "9876543210", "[UPI_1]": "ramesh@ybl", "[NAME_1]": "Anita Sharma"}

* The LLM nodes (route, classify, fact form, officer note) and the retrieval
  query only ever see the masked text.
* The regex identifiers (phones, UPI ids, accounts...) are extracted from the
  RAW text before masking, so the cyber cell still gets every number.
* The token map is returned only in the cyber-cell view (API: `pii.token_map`);
  the citizen view never needs it. In the cloud it goes to its own DynamoDB
  table (C12) with stricter access.
* The same value always gets the same token inside one complaint, so
  "[PHONE_1] called again" still reads correctly.

Detected locally by rules (deterministic, no cloud call):
  EMAIL, UPI, PHONE (Indian mobile), CARD (full 16-digit), AADHAAR (12 digits in
  4-4-4 groups), PAN, ACCOUNT (after "a/c", "account no"), IFSC, NAME (only in
  safe patterns: "my name is ...", "Mr/Mrs/Shri/Smt ...", "S/o ...", "name: ...").
URLs and transaction references are NOT masked: they identify the suspect's
infrastructure / the transaction, not the victim, and are needed as evidence.
Free-floating names outside those patterns are a known gap; Amazon Comprehend
PII detection covers them in the cloud version (C4 full).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services.identifiers import ACCOUNT, EMAIL, IFSC, PHONE, UPI

AADHAAR = re.compile(r"(?<!\d)[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}(?!\d)")
PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
CARD = re.compile(r"(?<!\w)(?:\d{4}[\s-]?){3}\d{4}(?!\w)")

_NAME_WORDS = r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})"
NAME_PATTERNS = [
    # trigger words in any case, the name itself must be Capitalised
    re.compile(r"\b(?i:my name is|i am|this is|mera naam|myself)\s+" + _NAME_WORDS),
    re.compile(r"\b(?i:mr|mrs|ms|miss|shri|smt|sri|dr|kumari)\.?\s+" + _NAME_WORDS),
    re.compile(r"\b(?i:[SDW]/O|son of|daughter of|wife of)\s+" + _NAME_WORDS),
    re.compile(r"\b(?i:name)\s*[:\-]\s*" + _NAME_WORDS),
]
# Words that follow "I am" but are not names.
NOT_NAMES = {"Not", "Very", "From", "Working", "Student", "Unable", "The", "A", "An", "In",
             "Facing", "Writing", "Filing", "Reporting", "Sorry", "Here", "Getting", "Being"}


@dataclass
class Masked:
    text: str
    token_map: dict[str, str] = field(default_factory=dict)  # token -> original value
    counts: dict[str, int] = field(default_factory=dict)      # kind -> how many distinct values

    def to_dict(self) -> dict:
        return {"masked_text": self.text, "token_map": self.token_map, "counts": self.counts}


def _spans(text: str) -> list[tuple[int, int, str]]:
    """(start, end, KIND) for every PII match; earlier kinds win overlaps."""
    found: list[tuple[int, int, str]] = []

    def add(s: int, e: int, kind: str) -> None:
        if s >= e or any(s < fe and fs < e for fs, fe, _ in found):
            return
        found.append((s, e, kind))

    for m in EMAIL.finditer(text):
        add(m.start(), m.end(), "EMAIL")
    for m in UPI.finditer(text):
        add(m.start(), m.end(), "UPI")
    for m in CARD.finditer(text):
        add(m.start(), m.end(), "CARD")
    for m in AADHAAR.finditer(text):
        add(m.start(), m.end(), "AADHAAR")
    for m in ACCOUNT.finditer(text):
        add(m.start(1), m.end(1), "ACCOUNT")
    for m in PHONE.finditer(text):
        add(m.start(), m.end(), "PHONE")
    for m in PAN.finditer(text):
        add(m.start(), m.end(), "PAN")
    for m in IFSC.finditer(text):
        add(m.start(1), m.end(1), "IFSC")
    for pat in NAME_PATTERNS:
        for m in pat.finditer(text):
            words = m.group(1).split()
            if words[0] in NOT_NAMES:
                continue
            add(m.start(1), m.end(1), "NAME")
    return sorted(found)


def _key(kind: str, value: str) -> tuple[str, str]:
    """Normalised value, so one number written two ways gets one token."""
    v = re.sub(r"[\s-]", "", value).lower()
    if kind == "PHONE":
        v = re.sub(r"\D", "", v)[-10:]
    return kind, v


def mask(text: str) -> Masked:
    text = text or ""
    spans = _spans(text)
    value_to_token: dict[tuple[str, str], str] = {}
    counts: dict[str, int] = {}
    out, last = [], 0
    for s, e, kind in spans:
        value = text[s:e]
        key = _key(kind, value)
        if key not in value_to_token:
            counts[kind] = counts.get(kind, 0) + 1
            value_to_token[key] = f"[{kind}_{counts[kind]}]"
        out.append(text[last:s])
        out.append(value_to_token[key])
        last = e
    out.append(text[last:])
    token_map: dict[str, str] = {}
    for s, e, kind in spans:
        key = _key(kind, text[s:e])
        token_map.setdefault(value_to_token[key], text[s:e])
    return Masked("".join(out), token_map, counts)


def unmask(text: str, token_map: dict[str, str]) -> str:
    """Put the original values back (cyber-cell view only)."""
    for token, value in token_map.items():
        text = text.replace(token, value)
    return text


def leaked_values(text: str, token_map: dict[str, str]) -> list[str]:
    """Original PII values still present in `text` (used by the PII-leak metric)."""
    return [v for v in token_map.values() if v and v in text]
