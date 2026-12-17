"""C7 part 1: constrained classification. The LLM picks one of the 29 label ids.

Three designs, compared on VAL by scripts/eval_c7.py (keep the best one):

  flat      one call, the full 29-label menu.
  two_step  call 1 picks one of 13 categories; if that category has more than
            one sub-category (financial_fraud, social_media_crime, hacking),
            call 2 picks among its subs only.
  shortlist the TF-IDF baseline proposes its top-k labels; the LLM picks
            one of those k.

In every design the reply schema has `label` as an enum of the allowed ids, so
Ollama cannot generate a label outside the menu. If the LLM still fails (server
down, invalid JSON twice), the TF-IDF top-1 is used, or the catch-all if no
TF-IDF model is loaded. `source` in the result says which one happened, so the
eval can report the fallback rate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Literal

from pydantic import BaseModel, Field, create_model

from app import config, taxonomy
from app.services.llm import LLMError, chat_json

Mode = Literal["flat", "two_step", "shortlist"]
Shortlister = Callable[[str, int], list[str]]  # (text, k) -> top-k label ids

SYSTEM = """You classify cybercrime complaints filed on India's National Cybercrime Reporting Portal.
Complaints are written by victims: often Hinglish, misspelled, without punctuation, and all digits removed.
Pick the ONE {what} that best describes the main crime the victim reports.
Focus on what happened to the victim (how the money was lost, what was hacked, who harassed them),
not on side details. {catch_all_rule}
Answer in JSON: first a one-sentence reason, then the {what} id exactly as written in the list.

{what_plural}:
{options}"""

CATCH_ALL_RULE = ("Use other_cyber_crime only when none of the specific options fits.")


@dataclass
class Classification:
    label: str
    reason: str = ""
    source: str = "llm"  # llm | fallback_tfidf | fallback_default
    mode: str = "flat"
    category: str | None = None  # two_step: the category picked in call 1
    candidates: list[str] = field(default_factory=list)  # shortlist: the k options shown
    error: str | None = None


def _choice_schema(options: list[str], field_name: str) -> type[BaseModel]:
    """A reply model whose `field_name` can only be one of `options`."""
    return create_model(
        "Choice",
        reason=(str, Field(description="one short sentence: why this option fits")),
        **{field_name: (Literal[tuple(options)], ...)},
    )


def prepare_text(text: str) -> str:
    words = (text or "").split()
    return " ".join(words[: config.MAX_COMPLAINT_WORDS])


def format_examples(examples: list[tuple[str, str]] | None, words: int = 60) -> str:
    """Similar past complaints (C6 retrieval) as few-shot hints for the prompt."""
    if not examples:
        return ""
    lines = ["Similar past complaints and the label officers gave them "
             "(hints only, the new complaint may differ):"]
    for i, (ex_text, ex_label) in enumerate(examples, 1):
        snippet = " ".join(ex_text.split()[:words])
        lines.append(f"{i}. [{ex_label}] {snippet}")
    return "\n".join(lines) + "\n\n"


def _ask(text: str, options: list[str], *, menu: str, what: str, what_plural: str,
         field_name: str, llm, examples: list[tuple[str, str]] | None = None) -> tuple[str, str]:
    rule = CATCH_ALL_RULE if any(o.startswith("other_cyber_crime") for o in options) else ""
    system = SYSTEM.format(what=what, what_plural=what_plural, options=menu, catch_all_rule=rule)
    user = f"{format_examples(examples)}Complaint:\n<<<\n{prepare_text(text)}\n>>>"
    reply = llm(system, user, _choice_schema(options, field_name))
    return getattr(reply, field_name), reply.reason


class Classifier:
    def __init__(self, mode: Mode = "flat", *, shortlister: Shortlister | None = None,
                 k: int = 5, llm=chat_json):
        if mode == "shortlist" and shortlister is None:
            raise ValueError("mode='shortlist' needs a shortlister (TF-IDF model)")
        self.mode, self.shortlister, self.k, self.llm = mode, shortlister, k, llm

    def classify(self, text: str, *, extra_candidates: list[str] | None = None,
                 examples: list[tuple[str, str]] | None = None) -> Classification:
        """extra_candidates / examples come from C6 retrieval (shortlist mode only):
        the labels of similar past cases join the TF-IDF top-k, and the cases
        themselves are shown to the LLM as few-shot hints."""
        candidates: list[str] = []
        try:
            if self.mode == "flat":
                label, reason = self._flat(text)
                return Classification(label, reason, mode="flat")
            if self.mode == "two_step":
                return self._two_step(text)
            candidates = self.shortlister(text, self.k)
            for extra in extra_candidates or []:
                if extra in taxonomy.LABEL_IDS and extra not in candidates:
                    candidates.append(extra)
            label, reason = _ask(text, candidates, menu=taxonomy.menu(candidates),
                                 what="label", what_plural="Labels", field_name="label",
                                 llm=self.llm, examples=examples)
            return Classification(label, reason, mode="shortlist", candidates=candidates)
        except LLMError as e:
            return self._fallback(text, str(e), candidates)

    # --- designs ---
    def _flat(self, text: str) -> tuple[str, str]:
        return _ask(text, taxonomy.LABEL_IDS, menu=taxonomy.menu(), what="label",
                    what_plural="Labels", field_name="label", llm=self.llm)

    def _two_step(self, text: str) -> Classification:
        cats = list(taxonomy.CATEGORIES)
        cat, reason = _ask(text, cats, menu=taxonomy.category_menu(), what="category",
                           what_plural="Categories", field_name="category", llm=self.llm)
        subs = taxonomy.subs_of(cat)
        if len(subs) == 1:
            return Classification(subs[0], reason, mode="two_step", category=cat)
        label, reason2 = _ask(text, subs, menu=taxonomy.menu(subs), what="label",
                              what_plural="Labels", field_name="label", llm=self.llm)
        return Classification(label, reason2, mode="two_step", category=cat)

    def _fallback(self, text: str, error: str, candidates: list[str]) -> Classification:
        if self.shortlister is not None:
            top = candidates[:1] or self.shortlister(text, 1)
            return Classification(top[0], source="fallback_tfidf", mode=self.mode,
                                  candidates=candidates, error=error)
        return Classification(taxonomy.CATCH_ALL, source="fallback_default", mode=self.mode,
                              error=error)
