"""Answer `help_question` intents from the playbooks: RAG over the playbook steps.

This is the clear-cut RAG use in the project: a general question ("how do I
block my card?", "which number do I call?") is matched against the 79 cited
citizen/cyber-cell steps with BM25, and the best citizen steps are returned
VERBATIM with their citations. No LLM writes the answer, so the answer cannot
contain an uncited action ("the model classifies, the playbooks prescribe").

The corpus is tiny (79 steps), so the BM25 index is built in memory on first use.
Each step is indexed with its text, its source title and authority, and the
labels it applies to, so "upi" or "sextortion" also reach the right steps.
"""

from __future__ import annotations

import re

from app import taxonomy
from app.schemas.playbook import SelectedStep
from app.services import playbooks as pb_mod
from app.services.retrieve import STOPWORDS


def tokenize(text: str) -> list[str]:
    """Like retrieve.tokenize but KEEPS digits: questions ask about "1930", "155260"."""
    words = re.sub(r"[^\w\s]", " ", text.lower()).split()
    return [w for w in words if w not in STOPWORDS and len(w) > 1]


_index = None


def _doc(step, src) -> str:
    labels = " ".join(l for r in step.match for l in r.labels)
    labels += " " + " ".join(taxonomy.LABELS.get(l, "") for r in step.match for l in r.labels)
    return f"{step.text} {src.title} {src.authority} {step.cite} {labels.replace('/', ' ').replace('_', ' ')}"


def _build():
    import bm25s
    pb = pb_mod.default()
    steps = [s for s in pb.steps if s.audience == "citizen"]
    retriever = bm25s.BM25()
    retriever.index([tokenize(_doc(s, pb.sources[s.source])) or ["_empty_"] for s in steps],
                    show_progress=False)
    return retriever, steps, pb


def answer(question: str, k: int = 3) -> dict:
    global _index
    if _index is None:
        _index = _build()
    retriever, steps, pb = _index
    q = [t for t in tokenize(question) if t in retriever.vocab_dict]
    found: list[SelectedStep] = []
    if q:
        idx, scores = retriever.retrieve([q], k=min(k, len(steps)), show_progress=False)
        for i, sc in zip(idx[0], scores[0]):
            if sc <= 0:
                continue
            s = steps[int(i)]
            src = pb.sources[s.source]
            found.append(SelectedStep(
                id=s.id, audience=s.audience, phase=s.phase, priority=s.priority, text=s.text,
                conditional=False, condition=None, authority=src.authority,
                source_title=src.title, cite=s.cite, url=src.url))
    if not found:
        return {"answer": "I could not find this in the official guidance I have. For any cyber fraud, "
                          "call the national helpline 1930 or report at cybercrime.gov.in.",
                "steps": []}
    return {"answer": "From the official guidance:", "steps": [s.model_dump() for s in found]}
