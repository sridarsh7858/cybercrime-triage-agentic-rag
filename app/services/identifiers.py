"""Regex extraction of numbers and IDs from a complaint (C7 part 2; C4 reuses it).

Deterministic on purpose: an LLM may change a digit, a regex never does.
Order matters: emails are found before UPI IDs (both contain '@'), and digits
already claimed by a phone, account or card number are not reused as a
transaction reference.

Full card numbers are never stored: only the last 4 digits.
"""

from __future__ import annotations

import re

from app.schemas.facts import Identifiers

EMAIL = re.compile(r"\b[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
# UPI VPA: handle@psp, where the PSP part has no dot (okaxis, ybl, paytm, upi...)
UPI = re.compile(r"\b[\w.-]{2,}@[A-Za-z][A-Za-z0-9]{1,30}\b(?!\.[A-Za-z])")
URL = re.compile(r"\b(?:https?://|www\.)[^\s<>\"']+", re.I)
# Indian mobile: optional +91 / 91- / 0 prefix, then 10 digits starting 6-9 (one space or
# dash allowed after the 5th digit: "98765 43210").
PHONE = re.compile(r"(?<![\d\w])(?:\+91[\s-]?|91[\s-]|0)?([6-9]\d{4})[\s-]?(\d{5})(?!\d)")
IFSC = re.compile(r"\b([A-Za-z]{4}0[A-Za-z0-9]{6})\b")
ACCOUNT = re.compile(r"(?:a/?c|acc(?:ount)?|account\s*(?:no|number))\.?\s*(?:no\.?|number)?"
                     r"\s*[:#-]?\s*(\d{9,18})\b", re.I)
CARD_FULL = re.compile(r"(?<!\w)(?:\d{4}[\s-]?){3}\d{4}(?!\w)")  # not inside a longer id
CARD_LAST4 = re.compile(r"(?:ending(?:\s+(?:with|in))?|last\s*4(?:\s*digits)?|x{4,}|\*{4,})"
                        r"\s*[:-]?\s*(\d{4})\b", re.I)
TXN_KEYWORD = re.compile(r"(?:utr|rrn|ref(?:erence)?|txn|transaction)\s*(?:id|no\.?|number)?"
                         r"\s*[:#-]?\s*([A-Za-z0-9]{10,22})\b", re.I)
BARE_RRN = re.compile(r"(?<!\w)\d{12}(?!\w)")  # UPI reference numbers are 12 digits
DATE = re.compile(
    r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)"
    r"[a-z]*\.?,?\s+\d{4}\b", re.I)

_NUM = r"(\d{1,3}(?:,\d{2,3})+|\d+)(?:\.(\d{1,2}))?"
AMOUNT_PREFIX = re.compile(r"(?:rs\.?|inr|₹|rupees?)\s*" + _NUM + r"(?:\s*(lakhs?|lacs?|crores?|k)\b)?", re.I)
AMOUNT_SUFFIX = re.compile(_NUM + r"\s*(lakhs?|lacs?|crores?|k)?\s*(?:/-|rs\b|rupees?\b|inr\b)", re.I)
AMOUNT_WORD = re.compile(_NUM + r"\s*(lakhs?|lacs?|crores?)\b", re.I)
_MULT = {"lakh": 1e5, "lac": 1e5, "crore": 1e7, "k": 1e3}


def _uniq(items):
    return list(dict.fromkeys(items))


def _amount(num: str, dec: str | None, unit: str | None) -> float:
    value = float(num.replace(",", "") + (f".{dec}" if dec else ""))
    if unit:
        value *= _MULT[unit.lower().rstrip("s")]
    return value


def extract_identifiers(text: str) -> Identifiers:
    text = text or ""
    emails = _uniq(m.group(0).lower() for m in EMAIL.finditer(text))
    no_email = EMAIL.sub(" ", text)
    upi = _uniq(m.group(0).lower() for m in UPI.finditer(no_email))
    urls = _uniq(m.group(0).rstrip(".,)") for m in URL.finditer(text))

    claimed: set[str] = set()  # digit strings already explained by another field

    card_last4 = []
    for m in CARD_FULL.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        claimed.add(digits)
        card_last4.append(digits[-4:])
    card_last4 += [m.group(1) for m in CARD_LAST4.finditer(text)]

    accounts = []
    for m in ACCOUNT.finditer(text):
        accounts.append(m.group(1))
        claimed.add(m.group(1))

    phones = []
    for m in PHONE.finditer(no_email):
        number = m.group(1) + m.group(2)
        if number in claimed or any(number in c for c in claimed):
            continue
        phones.append(number)
        claimed.add(number)

    def unclaimed(digits: str) -> bool:
        return not any(digits in c or c in digits for c in claimed)

    refs = [m.group(1) for m in TXN_KEYWORD.finditer(text)
            if any(ch.isdigit() for ch in m.group(1)) and unclaimed(m.group(1))]
    refs += [m.group(0) for m in BARE_RRN.finditer(text) if unclaimed(m.group(0))]

    # amounts: the three patterns can overlap ("Rs 2 lakh"), keep the first match
    # at each position, then report in text order
    found: list[tuple[int, int, float]] = []
    for pattern in (AMOUNT_PREFIX, AMOUNT_SUFFIX, AMOUNT_WORD):
        for m in pattern.finditer(text):
            if any(s <= m.start() < e or m.start() <= s < m.end() for s, e, _ in found):
                continue
            found.append((m.start(), m.end(), _amount(m.group(1), m.group(2), m.group(3))))
    amounts = [value for _, _, value in sorted(found)]

    return Identifiers(
        amounts_inr=_uniq(amounts),
        phones=_uniq(phones),
        upi_ids=upi,
        emails=emails,
        urls=urls,
        ifsc=_uniq(m.group(1).upper() for m in IFSC.finditer(text)),
        bank_accounts=_uniq(accounts),
        transaction_refs=_uniq(refs),
        card_last4=_uniq(card_last4),
        dates=_uniq(m.group(0) for m in DATE.finditer(text)),
    )
