"""Live case store + linked cases (C12/C13, local version).

Every filed complaint and every scam report is appended to a JSONL file
(config.CASES_FILE, under /data/ so it is never committed). On AWS this becomes
a DynamoDB table; the functions below are the interface to keep.

Linking (for the cyber cell): two cases are linked when
  * they share a suspect identifier (phone, UPI ID, URL, email, bank account),
    the strongest signal: same fraudster or same mule account; or
  * their texts are very similar (BM25 over the stored case texts), e.g. the
    same scam script sent to many people.
This is retrieval over LIVE cases, not over the training set.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app import config
from app.services.scam import tokenize

ID_KINDS = ("phones", "upi_ids", "urls", "emails", "bank_accounts")
_lock = threading.Lock()


def _path() -> Path:
    p = Path(config.CASES_FILE)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _norm_id(kind: str, v: str) -> str:
    v = v.strip().lower()
    if kind == "urls":
        v = re.sub(r"^https?://(www\.)?", "", v).rstrip("/")
    return v


def all_cases() -> list[dict]:
    p = _path()
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def get(case_id: str) -> dict | None:
    return next((c for c in all_cases() if c["id"] == case_id), None)


def save(*, kind: str, text: str, identifiers: dict | None, label: str | None = None,
         priority: int | None = None, origin: str = "direct") -> dict:
    """kind = complaint | scam_report. Stores what linking needs, not the full result."""
    rec = {
        "id": uuid.uuid4().hex[:12],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kind": kind, "origin": origin, "label": label, "priority": priority,
        "text": text[:4000],
        "identifiers": {k: list((identifiers or {}).get(k) or []) for k in ID_KINDS},
    }
    with _lock, _path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def linked(case_id: str, *, k: int = 5, min_text_score: float = 0.35) -> list[dict]:
    """Cases linked to `case_id`: shared identifiers first, then similar text."""
    cases = all_cases()
    me = next((c for c in cases if c["id"] == case_id), None)
    if me is None:
        return []
    others = [c for c in cases if c["id"] != case_id]
    if not others:
        return []
    mine = {(kd, _norm_id(kd, v)) for kd in ID_KINDS for v in me["identifiers"].get(kd, [])}

    links: dict[str, dict] = {}
    for c in others:
        theirs = {(kd, _norm_id(kd, v)) for kd in ID_KINDS for v in c["identifiers"].get(kd, [])}
        shared = mine & theirs
        if shared:
            links[c["id"]] = {"reason": "shared identifier",
                              "shared": [f"{kd[:-1].replace('_', ' ')}: {v}" for kd, v in sorted(shared)],
                              "score": 1.0 + len(shared)}

    # text similarity: BM25 scores normalised by the query's self-score
    q = tokenize(me["text"])
    if q:
        import bm25s
        docs = [tokenize(c["text"]) or ["_empty_"] for c in others]
        r = bm25s.BM25()
        r.index(docs + [q], show_progress=False)  # self included to normalise
        qq = [t for t in q if t in r.vocab_dict]
        if qq:
            idx, scores = r.retrieve([qq], k=min(len(docs) + 1, k + 1), show_progress=False)
            self_score = max(float(s) for s in scores[0]) or 1.0
            for i, sc in zip(idx[0], scores[0]):
                i = int(i)
                if i >= len(others):
                    continue  # the query itself
                rel = float(sc) / self_score
                if rel >= min_text_score:
                    cid = others[i]["id"]
                    if cid in links:
                        links[cid]["reason"] += " + similar text"
                        links[cid]["text_similarity"] = round(rel, 2)
                    else:
                        links[cid] = {"reason": "similar text", "shared": [],
                                      "text_similarity": round(rel, 2), "score": rel}

    by_id = {c["id"]: c for c in others}
    out = []
    for cid, info in sorted(links.items(), key=lambda kv: -kv[1]["score"])[:k]:
        c = by_id[cid]
        out.append({"id": cid, "kind": c["kind"], "label": c.get("label"),
                    "created_at": c["created_at"], "snippet": " ".join(c["text"].split()[:30]),
                    **{k2: v for k2, v in info.items() if k2 != "score"}})
    return out
