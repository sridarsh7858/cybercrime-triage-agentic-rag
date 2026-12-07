"""C8: the shape of a playbook step and of the source it cites.

"The model classifies. The playbooks prescribe." Every action the system shows
is one of these steps, and every step points at a Source: an official page
(RBI, I4C/MHA, CERT-In, NPCI, DoT, SEBI, MeitY, NCPCR, NCW, FIU-IND, MITRE
ATT&CK, the Acts on India Code) that says what the step says.

A step is picked by MATCH RULES, never by keywords in the complaint text:

    "match": [
        {"labels": ["financial_fraud/*"]},                        # always for these labels
        {"labels": ["social_media_crime/job_fraud"],              # only when the fact form
         "when": {"money_lost": true}}                            #   says money was lost
    ]

A label pattern is an exact label id, "<category>/*" or "*" (every label).
`when` conditions read the C7 fact form (app/schemas/facts.py). A fact that the
complaint does not mention is UNKNOWN, not false: the step is still shown but
marked conditional ("if you lost money ..."), so a vague complaint never hides
the golden-hour steps. A fact that is explicitly false removes the step.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.facts import ContactChannel, Method, Recency

Audience = Literal["citizen", "cyber_cell"]
Phase = Literal["immediate", "within_24h", "follow_up"]
PHASE_ORDER: dict[str, int] = {"immediate": 0, "within_24h": 1, "follow_up": 2}

# How a source URL was checked on `verified_on`:
#   page_text       page fetched, the text supporting the steps was read
#   page_title      page fetched, only its title / identity was confirmed
#   search_listing  found on the official site through a search; the page itself
#                   could not be fetched by script (bot block / timeout).
#                   These need one manual look in a browser.
VerifiedHow = Literal["page_text", "page_title", "search_listing"]


class Source(BaseModel):
    authority: str = Field(description="Who published it, e.g. 'Reserve Bank of India'.")
    title: str = Field(description="Name of the document or page.")
    url: str
    verified_on: str = Field(description="ISO date the URL was last checked.")
    verified_how: VerifiedHow

    @field_validator("url")
    @classmethod
    def _https(cls, v: str) -> str:
        if not v.startswith("https://"):
            raise ValueError(f"source url must be https: {v}")
        return v


class When(BaseModel):
    """Conditions on the fact form. All given conditions must hold."""

    money_lost: bool | None = None
    methods_any: list[Method] | None = None
    contact_channel_any: list[ContactChannel] | None = None
    recency_any: list[Recency] | None = None

    model_config = {"extra": "forbid"}


class MatchRule(BaseModel):
    labels: list[str] = Field(min_length=1)
    when: When | None = None

    model_config = {"extra": "forbid"}


class Step(BaseModel):
    id: str
    audience: Audience
    phase: Phase
    priority: int = Field(ge=1, le=99, description="Order inside a phase, 1 = first.")
    match: list[MatchRule] = Field(min_length=1)
    exclude_labels: list[str] = Field(default_factory=list)
    text: str = Field(min_length=20)
    source: str = Field(description="Key into the source registry (sources.json).")
    cite: str = Field(description="Pinpoint inside the source: para, section, rule.")

    model_config = {"extra": "forbid"}


class PlaybookFile(BaseModel):
    """One file in app/data/playbooks/ (other than sources.json)."""

    playbook: str
    revision: str
    description: str
    steps: list[Step]


class SelectedStep(BaseModel):
    """A step as the pipeline returns it: text plus its full citation."""

    id: str
    audience: Audience
    phase: Phase
    priority: int
    text: str
    conditional: bool = Field(description="True when a `when` fact was not mentioned "
                                          "in the complaint; show as 'if this applies'.")
    condition: str | None = Field(None, description="Human-readable condition, if conditional.")
    authority: str
    source_title: str
    cite: str
    url: str
