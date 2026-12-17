"""Run one message through the Phase 2 pipeline and print a readable result.

    uv run python scripts/run_pipeline.py "Rs 20000 debited after I scanned a QR code ..."
    uv run python scripts/run_pipeline.py --json "hello"
    uv run python scripts/run_pipeline.py --demo        # 4 sample messages, one per intent
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.pipeline.graph import run  # noqa: E402

DEMO = [
    "hi",
    "how do I block my debit card",
    "I got an SMS saying my electricity connection will be cut tonight, call this number. Is this a scam?",
    "Yesterday a person called saying he is from SBI customer care and my KYC is pending. He sent a "
    "link on whatsapp, I opened it and entered my card details and OTP. Then Rs 45000 was debited "
    "from my account in two transactions. His number is 9876543210. Please help me get my money back.",
]


def show(out: dict) -> None:
    print(f"\nintent: {out['intent']}  ({out['route']['source']}: {out['route']['reason']})")
    if out.get("reply"):
        print("reply:", out["reply"])
    if out.get("help"):
        print(out["help"]["answer"])
        for s in out["help"]["steps"]:
            print(f"  - {s['text']}\n      [{s['authority']}: {s['source_title']}, {s['cite']}]")
    if out.get("classification"):
        c = out["classification"]
        print(f"label: {c['label']}  (source {c['source']}; candidates {c['candidates']})")
        print(f"reason: {c['reason']}")
    for h in out.get("hits") or []:
        print(f"  similar case #{h['id']} [{h['label']}] bm25={h['bm25_rank']} vec={h['vec_rank']} "
              f"rerank={h['rerank_score'] and round(h['rerank_score'], 2)}: {h['snippet'][:110]}")
    if out.get("facts"):
        print("facts:", json.dumps(out["facts"]["text"]))
        ids = {k: v for k, v in out["facts"]["identifiers"].items() if v}
        print("identifiers:", ids)
    if out.get("summary"):
        s = out["summary"]
        print(f"PRIORITY {s['priority']}/5  ({'; '.join(s['priority_reasons'])})")
        print("headline:", s["headline"])
    for aud, steps in (out.get("plan") or {}).items():
        print(f"\n{aud.upper()} STEPS ({len(steps)})")
        for s in steps:
            cond = f" ({s['condition']})" if s["conditional"] else ""
            print(f"  [{s['phase']}] {s['text'][:120]}{cond}\n      cite: {s['authority']} - {s['cite']}")
    print("\ntimings ms:", out["timings"])
    if out.get("errors"):
        print("ERRORS:", out["errors"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    texts = DEMO if a.demo else [a.text or sys.stdin.read()]
    for t in texts:
        print("=" * 100 + f"\n> {t}")
        out = run(t)
        print(json.dumps(out, indent=2, default=str) if a.json else "", end="")
        if not a.json:
            show(out)


if __name__ == "__main__":
    main()
