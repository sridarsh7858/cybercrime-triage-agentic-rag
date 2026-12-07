"""C7 part 2: the fact form, the structured facts the playbooks (C8) and the
priority score (C9) will read.

Two kinds of facts, filled by two different tools:

  TextFacts    things a reader can tell from the WORDS of the complaint
               (how the fraudster made contact, which trick was used, was
               money lost). Filled by the LLM, mostly with enums, and every
               field may stay empty. Empty = "not mentioned", never a guess.

  Identifiers  numbers and IDs (amount, phone, UPI ID, UTR, IFSC, card last-4,
               URLs, emails, dates). Filled by REGEX in
               app/services/identifiers.py, never by the LLM: an LLM can
               invent or alter a digit, a regex cannot. The I4C dataset has all
               digits stripped, so these are tested with hand-written unit tests,
               not on the dataset.

FactForm = both together; this is what the pipeline passes on.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ContactChannel = Literal[
    "phone_call", "sms", "whatsapp", "social_media", "email", "website_or_app",
    "in_person", "other",
]

Method = Literal[
    "otp_shared",             # victim told someone an OTP / PIN
    "card_details_shared",    # card number, CVV or expiry given away
    "link_clicked",           # clicked a link in SMS / email / chat
    "remote_access_app",      # installed AnyDesk, TeamViewer, QuickSupport, screen share
    "qr_code_or_collect",     # scanned a QR code or approved a UPI collect request
    "fake_kyc_update",        # "your KYC / account / SIM will be blocked"
    "fake_customer_care",     # found a fake helpline number (often via search)
    "impersonation",          # posed as police, officer, bank, relative, friend, boss
    "job_or_task_offer",      # part-time job, task, review / like-and-earn
    "investment_or_trading",  # trading, crypto, doubling, high-return scheme
    "loan_app",               # instant-loan app, recovery harassment
    "sextortion",             # recorded video call / intimate images used for blackmail
    "account_hacked",         # victim's account was taken over
    "sim_swap",               # SIM blocked / duplicate SIM issued
    "online_purchase",        # bought / sold something online, not delivered or not paid
]

Recency = Literal["today_or_yesterday", "within_week", "older"]

ActionTaken = Literal[
    "contacted_bank", "blocked_card_or_account", "called_1930", "police_complaint",
    "reported_to_platform",
]

IdentifierKind = Literal[
    "phone_number", "upi_id", "bank_account", "website_or_url", "social_media_profile",
    "email_address", "app_name",
]


class TextFacts(BaseModel):
    """What the LLM fills. Field descriptions are part of the JSON schema it sees."""

    contact_channel: ContactChannel | None = Field(
        None, description="How the fraudster or offender first reached the victim. null if not said.")
    methods: list[Method] = Field(
        default_factory=list, description="Tricks or methods the complaint explicitly describes. "
                                          "Empty list if none.")
    money_lost: bool | None = Field(
        None, description="true if the victim says money was taken or paid, false if they say "
                          "no money was lost, null if not said.")
    platforms: list[str] = Field(
        default_factory=list, description="Names of banks, apps, websites or social networks "
                                          "written in the complaint, copied exactly as written.")
    suspect_identifiers_mentioned: list[IdentifierKind] = Field(
        default_factory=list, description="Kinds of identifiers of the suspect the victim says "
                                          "they have (even if the value itself is missing).")
    recency: Recency | None = Field(
        None, description="How long ago it happened, only if the complaint says it "
                          "(e.g. 'today', 'yesterday', 'last month'). null if not said.")
    actions_taken: list[ActionTaken] = Field(
        default_factory=list, description="Steps the victim already took. Empty list if none said.")


class Identifiers(BaseModel):
    """What the regex extractor fills. Values are normalised strings."""

    amounts_inr: list[float] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)          # 10-digit Indian mobile numbers
    upi_ids: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    urls: list[str] = Field(default_factory=list)
    ifsc: list[str] = Field(default_factory=list)
    bank_accounts: list[str] = Field(default_factory=list)
    transaction_refs: list[str] = Field(default_factory=list)  # UPI RRN / UTR / txn ids
    card_last4: list[str] = Field(default_factory=list)       # never the full card number
    dates: list[str] = Field(default_factory=list)            # as written


class FactForm(BaseModel):
    text: TextFacts
    identifiers: Identifiers
    source: str = "llm"  # llm | regex_only (LLM failed; text facts left empty)
