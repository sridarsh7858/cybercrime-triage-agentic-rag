"""C5 router evaluation (C14 metric: routing accuracy).

    uv run python scripts/eval_router.py            # rules + LLM
    uv run python scripts/eval_router.py --rules    # rules only (no Ollama)

Data: eval_sets/router_gold.json (60 hand-written messages, 15 per intent)
plus N real VAL complaints (default 40, all gold = complaint).
Reports accuracy, per-intent precision/recall, how many messages the rules
decided alone, and the confusion matrix. The safety-critical error is a real
complaint routed to small_talk / help_question (the victim would not be filed):
reported separately as "complaints lost".
Output: data/i4c_cyberguard/c5/router_report.txt
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from sklearn.metrics import classification_report, confusion_matrix  # noqa: E402

from app.services.router import INTENTS, Route, route, rule_route  # noqa: E402

OUT = ROOT / "data/i4c_cyberguard/c5"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules", action="store_true", help="rules only (unmatched -> complaint)")
    ap.add_argument("--n-real", type=int, default=40)
    args = ap.parse_args()

    gold = json.loads((ROOT / "eval_sets/router_gold.json").read_text(encoding="utf-8"))
    rows = [(t, intent, "synthetic") for intent in INTENTS for t in gold[intent]]
    if args.n_real:
        from eval_c7 import load_split
        val = load_split("val").sample(args.n_real, random_state=42)
        rows += [(t, "complaint", "real_val") for t in val["text"]]

    recs = []
    for text, true, src in rows:
        r = (rule_route(text) or Route("complaint", "default")) if args.rules else route(text)
        recs.append({"text": text[:120], "true": true, "pred": r.intent, "by": r.source, "set": src})
    df = pd.DataFrame(recs)
    OUT.mkdir(parents=True, exist_ok=True)
    tag = "rules" if args.rules else "rules_llm"
    df.to_csv(OUT / f"router_{tag}.csv", index=False)

    lost = df[(df["true"] == "complaint") & df["pred"].isin(["small_talk", "help_question"])]
    lines = [
        f"C5 router eval ({tag}) - {len(df)} messages "
        f"({(df['set'] == 'synthetic').sum()} synthetic, {(df['set'] == 'real_val').sum()} real VAL complaints)",
        f"accuracy {(df['true'] == df['pred']).mean():.3f}",
        f"decided by rules alone: {(df['by'] == 'rule').mean():.1%}",
        f"real VAL complaints routed as complaint: "
        f"{(df.loc[df['set'] == 'real_val', 'pred'] == 'complaint').mean():.1%}",
        f"complaints lost (sent to small_talk/help): {len(lost)}",
        "", classification_report(df["true"], df["pred"], labels=list(INTENTS), zero_division=0),
        "confusion (rows = true, cols = predicted):",
        pd.DataFrame(confusion_matrix(df["true"], df["pred"], labels=list(INTENTS)),
                     index=INTENTS, columns=INTENTS).to_string(),
        "", "errors:",
        df[df["true"] != df["pred"]][["true", "pred", "by", "text"]].to_string(index=False),
    ]
    report = "\n".join(lines)
    print(report)
    (OUT / f"router_report_{tag}.txt").write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
