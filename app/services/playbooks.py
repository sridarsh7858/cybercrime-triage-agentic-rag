"""C8: pick the playbook steps for a classified complaint (deterministic, no LLM).

    plan = playbooks.plan("financial_fraud/upi", facts)      # facts: TextFacts | None
    plan["citizen"]      -> list[SelectedStep], ordered by phase then priority
    plan["cyber_cell"]   -> same for the officer

Selection is a lookup, not retrieval: the label (from C7) picks the steps, and
the fact form only switches conditional steps on or off. That is why it cannot
hallucinate and costs nothing. Every returned step carries its authority, the
document title, a pinpoint citation and the URL.

Files: app/data/playbooks/sources.json (the citation registry) and every other
*.json there (one playbook per crime family). They are validated when loaded:
an unknown label, an unknown source key or a duplicate step id is an error,
not a silent skip.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.schemas.facts import TextFacts
from app.schemas.playbook import (
    PHASE_ORDER, Audience, PlaybookFile, SelectedStep, Source, Step, When,
)
from app.taxonomy import CATEGORIES, LABEL_IDS, cat_of

PLAYBOOK_DIR = Path(__file__).resolve().parents[1] / "data" / "playbooks"
SOURCES_FILE = "sources.json"

# Three-valued result of checking a `when` against the fact form.
YES, NO, UNKNOWN = "yes", "no", "unknown"


@dataclass(frozen=True)
class Playbooks:
    steps: tuple[Step, ...]
    sources: dict[str, Source]
    files: dict[str, str]  # step id -> file it came from (for reports)


# --------------------------------------------------------------------------- #
# Label patterns
# --------------------------------------------------------------------------- #
def pattern_matches(pattern: str, label: str) -> bool:
    """'*' = any label, 'category/*' = any label of that category, else exact id."""
    if pattern == "*":
        return True
    if pattern.endswith("/*"):
        return cat_of(label) == pattern[:-2]
    return pattern == label


def _check_pattern(pattern: str, where: str) -> None:
    ok = (pattern == "*"
          or (pattern.endswith("/*") and pattern[:-2] in CATEGORIES)
          or pattern in LABEL_IDS)
    if not ok:
        raise ValueError(f"{where}: unknown label pattern {pattern!r}")


# --------------------------------------------------------------------------- #
# Loading + validation
# --------------------------------------------------------------------------- #
def load(directory: Path = PLAYBOOK_DIR) -> Playbooks:
    raw_sources = json.loads((directory / SOURCES_FILE).read_text(encoding="utf-8"))["sources"]
    sources = {k: Source.model_validate(v) for k, v in raw_sources.items()}

    steps: list[Step] = []
    files: dict[str, str] = {}
    for path in sorted(directory.glob("*.json")):
        if path.name == SOURCES_FILE:
            continue
        pb = PlaybookFile.model_validate_json(path.read_text(encoding="utf-8"))
        for step in pb.steps:
            where = f"{path.name}:{step.id}"
            if step.id in files:
                raise ValueError(f"{where}: duplicate step id (also in {files[step.id]})")
            if step.source not in sources:
                raise ValueError(f"{where}: unknown source {step.source!r}")
            for rule in step.match:
                for p in rule.labels:
                    _check_pattern(p, where)
            for p in step.exclude_labels:
                _check_pattern(p, where)
            files[step.id] = path.name
            steps.append(step)

    if not steps:
        raise RuntimeError(f"no playbook steps found in {directory}")
    return Playbooks(steps=tuple(steps), sources=sources, files=files)


@lru_cache(maxsize=1)
def default() -> Playbooks:
    return load()


# --------------------------------------------------------------------------- #
# Conditions
# --------------------------------------------------------------------------- #
def _check_when(when: When, facts: TextFacts | None) -> tuple[str, list[str]]:
    """Return (YES | NO | UNKNOWN, readable parts of the condition that were unknown)."""
    results: list[str] = []
    unknown_parts: list[str] = []

    def record(result: str, readable: str) -> None:
        results.append(result)
        if result == UNKNOWN:
            unknown_parts.append(readable)

    if when.money_lost is not None:
        value = facts.money_lost if facts else None
        readable = "you lost money" if when.money_lost else "no money was lost"
        record(UNKNOWN if value is None else (YES if value == when.money_lost else NO), readable)

    if when.methods_any:
        methods = facts.methods if facts else []
        readable = "this happened: " + " / ".join(m.replace("_", " ") for m in when.methods_any)
        # An empty list means the complaint described no method: unknown, not "no".
        record(UNKNOWN if not methods else (YES if set(methods) & set(when.methods_any) else NO),
               readable)

    if when.contact_channel_any:
        value = facts.contact_channel if facts else None
        readable = "you were contacted by " + " / ".join(c.replace("_", " ") for c in when.contact_channel_any)
        record(UNKNOWN if value is None else (YES if value in when.contact_channel_any else NO), readable)

    if when.recency_any:
        value = facts.recency if facts else None
        readable = "it happened " + " / ".join(r.replace("_", " ") for r in when.recency_any)
        record(UNKNOWN if value is None else (YES if value in when.recency_any else NO), readable)

    if NO in results:
        return NO, []
    if UNKNOWN in results:
        return UNKNOWN, unknown_parts
    return YES, []


def _match(step: Step, label: str, facts: TextFacts | None) -> tuple[bool, str | None]:
    """Does the step apply? Returns (applies, condition text if only conditionally)."""
    if any(pattern_matches(p, label) for p in step.exclude_labels):
        return False, None

    best: tuple[bool, str | None] = (False, None)
    for rule in step.match:
        if not any(pattern_matches(p, label) for p in rule.labels):
            continue
        if rule.when is None:
            return True, None                      # unconditional match wins outright
        result, parts = _check_when(rule.when, facts)
        if result == YES:
            return True, None
        if result == UNKNOWN and not best[0]:
            best = (True, "if " + " and ".join(parts))
    return best


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def select(label: str, facts: TextFacts | None, audience: Audience,
           playbooks: Playbooks | None = None) -> list[SelectedStep]:
    """Steps for one audience, ordered: phase (immediate -> follow_up), then priority.

    Definite steps come before conditional ones inside the same phase.
    """
    if label not in LABEL_IDS:
        raise ValueError(f"unknown label {label!r}")
    pb = playbooks or default()

    chosen: list[SelectedStep] = []
    for step in pb.steps:
        if step.audience != audience:
            continue
        applies, condition = _match(step, label, facts)
        if not applies:
            continue
        src = pb.sources[step.source]
        chosen.append(SelectedStep(
            id=step.id, audience=step.audience, phase=step.phase, priority=step.priority,
            text=step.text, conditional=condition is not None, condition=condition,
            authority=src.authority, source_title=src.title, cite=step.cite, url=src.url,
        ))

    chosen.sort(key=lambda s: (PHASE_ORDER[s.phase], s.conditional, s.priority, s.id))
    return chosen


def plan(label: str, facts: TextFacts | None = None,
         playbooks: Playbooks | None = None) -> dict[str, list[SelectedStep]]:
    """Both audiences at once: what the pipeline's playbook node returns."""
    return {aud: select(label, facts, aud, playbooks) for aud in ("citizen", "cyber_cell")}


def coverage(playbooks: Playbooks | None = None) -> dict[str, dict[str, int]]:
    """For every label: how many citizen / cyber-cell steps apply with NO facts known
    (definite + conditional). Used by the tests and scripts/playbook_report.py."""
    pb = playbooks or default()
    out: dict[str, dict[str, int]] = {}
    for label in LABEL_IDS:
        row: dict[str, int] = {}
        for aud in ("citizen", "cyber_cell"):
            steps = select(label, None, aud, pb)
            row[aud] = len(steps)
            row[f"{aud}_definite"] = sum(not s.conditional for s in steps)
        out[label] = row
    return out
