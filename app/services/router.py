"""C5: route each message to one of 4 intents.

  small_talk     "hi", "thanks", "who are you"          -> canned reply, nothing stored
  help_question  "how do I block my card?"               -> cited answer from the playbooks
  scam_check     "I got this SMS, is it a scam?"         -> label + immediate citizen steps
  complaint      "Rs 20,000 was debited after a call..." -> full triage, goes to the cyber cell

Two stages, cheapest first:
  1. rules: very short greetings, explicit "is this a scam" phrasing, "how do/can I"
     questions without a first-person loss story; and long texts (>= 40 words)
     are complaints (the portal's complaints have a median of ~50 words).
  2. otherwise one constrained LLM call (enum of the 4 intents).
If the LLM fails, the default is "complaint": a real victim must never be
dropped as small talk.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from app.services.llm import LLMError, chat_json

Intent = Literal["small_talk", "help_question", "scam_check", "complaint"]
INTENTS: tuple[str, ...] = ("small_talk", "help_question", "scam_check", "complaint")

GREETING = re.compile(
    r"^\s*(hi+|hello+|hey+|hii+|namaste|namaskar|good (morning|afternoon|evening|night)|"
    r"thanks?|thank you|thanku|ok(ay)?|bye|who are you|what can you do)\b[\s!.?]*$", re.I)
SCAM_CHECK = re.compile(
    r"\b(is (this|it) (a )?(scam|fraud|fake|genuine|real|safe)|scam hai( kya)?|fraud hai( kya)?|"
    r"should i (click|pay|reply|trust)|is this link safe|kya ye (sahi|fraud|fake) hai)\b", re.I)
HOW_TO = re.compile(
    r"^\s*(how (do|can|to|should)|what (should|is|are|happens)|where (do|can|to)|"
    r"which (number|helpline|website)|kaise|kahan)\b", re.I)
LOSS_STORY = re.compile(
    r"\b(i lost|my (account|money)|debited|deducted|was hacked|got hacked|someone (used|took|hacked)|"
    r"paise kat|kat gaye|kat gya|scammed me|cheated me|fraud (happened|hua) (with|to) me)\b", re.I)

SYSTEM = """You sort messages sent to an Indian cybercrime help desk into ONE intent:
- small_talk: greetings, thanks, chit-chat, questions about the assistant itself.
- help_question: a general question about cyber safety or reporting (how to block a card, the helpline number,
  how to report), with no incident that happened to the sender.
- scam_check: the sender shows or describes a message, call, link or offer and asks whether it is a scam,
  and nothing has been lost yet.
- complaint: something already happened to the sender (money lost, account hacked, harassed,
  impersonated, threatened) and they are reporting it.
If unsure between complaint and anything else, choose complaint.
Answer in JSON: a one-sentence reason, then the intent."""


class IntentReply(BaseModel):
    reason: str = Field(description="one short sentence")
    intent: Intent


@dataclass
class Route:
    intent: str
    source: str  # rule | llm | fallback
    reason: str = ""


def rule_route(text: str) -> Route | None:
    t = (text or "").strip()
    if not t:
        return Route("small_talk", "rule", "empty message")
    n_words = len(t.split())
    if GREETING.match(t):
        return Route("small_talk", "rule", "greeting / courtesy")
    if SCAM_CHECK.search(t) and not LOSS_STORY.search(t):
        return Route("scam_check", "rule", "asks whether something is a scam")
    if HOW_TO.match(t) and not LOSS_STORY.search(t) and n_words <= 30:
        return Route("help_question", "rule", "general how-to question")
    if n_words >= 40:
        return Route("complaint", "rule", "long incident description")
    return None


def route(text: str, *, llm=chat_json) -> Route:
    r = rule_route(text)
    if r is not None:
        return r
    try:
        reply = llm(SYSTEM, f"Message:\n<<<\n{text.strip()[:1500]}\n>>>", IntentReply,
                    max_tokens=120)
        return Route(reply.intent, "llm", reply.reason)
    except LLMError as e:
        return Route("complaint", "fallback", f"router LLM failed: {e}")
