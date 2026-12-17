"""C7 eval of the fact form (TextFacts) against a hand-labelled gold set.

Two commands:

  sample   draw ~100 VAL rows (spread over categories) into a CSV for hand
           labelling: data/i4c_cyberguard/c7/facts_gold.csv. Never overwrites.
  score    run the LLM fact extractor on every row marked done=y and compare
           field by field. Writes facts_pred_<model>.csv + facts_report_<model>.txt

How to label (open facts_gold.csv in Excel or any editor):
  * read `text`; fill ONLY what the text says. Leave a cell empty for null / [].
  * list fields (methods, platforms, suspect_identifiers_mentioned,
    actions_taken): values separated by ';'   e.g.  otp_shared;link_clicked
  * money_lost: yes / no / empty.   platforms: names as written in the text.
  * allowed values are listed in app/schemas/facts.py; `score` rejects typos.
  * set done=y on each finished row (you can score a partly labelled file).

Metrics (the question is "can the form be trusted?", so errors are split):
  single fields (contact_channel, money_lost, recency):
     accuracy, and hallucination = model filled it while gold is empty.
  list fields: micro precision / recall / F1 over items.
  overall: % rows with at least one hallucinated fact (an item or value the
  gold does not contain).

Run:
  .venv/Scripts/python scripts/eval_facts.py sample
  .venv/Scripts/python scripts/eval_facts.py score [--model llama3.2]
"""

from __future__ import annotations

import argparse
import sys
import typing
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.schemas.facts import TextFacts  # noqa: E402

DATA_DIR = ROOT / "data/i4c_cyberguard"
OUT_DIR = DATA_DIR / "c7"
GOLD = OUT_DIR / "facts_gold.csv"
SEED = 42

SINGLE = ["contact_channel", "money_lost", "recency"]
LISTS = ["methods", "platforms", "suspect_identifiers_mentioned", "actions_taken"]


def allowed_values(field: str) -> set[str] | None:
    """Enum values of a field from the schema (None = free text, e.g. platforms)."""
    ann = TextFacts.model_fields[field].annotation
    for arg in typing.get_args(ann) or (ann,):
        inner = typing.get_args(arg)
        if typing.get_origin(arg) is typing.Literal:
            return set(inner)
        if inner and typing.get_origin(inner[0]) is typing.Literal:
            return set(typing.get_args(inner[0]))
    return None


# ---------- sample ----------
def cmd_sample(args) -> None:
    if GOLD.exists():
        sys.exit(f"{GOLD} exists; not overwriting your labels")
    df = pd.read_csv(DATA_DIR / "labeled.csv", dtype={"text": str})
    df = df.merge(pd.read_csv(DATA_DIR / "split.csv"), on="id")
    val = df[(df["split"] == "val") & df["n_words"].between(12, 200)]
    # half spread evenly over categories, half proportional (mostly financial fraud,
    # which is where the playbook conditions need the facts most)
    per_cat = max(1, args.n // 2 // val["label_cat"].nunique())
    even = val.groupby("label_cat", group_keys=False).apply(
        lambda g: g.sample(min(len(g), per_cat), random_state=SEED))
    rest = val.drop(even.index).sample(args.n - len(even), random_state=SEED)
    out = pd.concat([even, rest]).sample(frac=1, random_state=SEED)
    sheet = out[["id", "label_sub", "text"]].copy()
    for col in SINGLE + LISTS:
        sheet[col] = ""
    sheet["done"] = ""
    sheet["notes"] = ""
    OUT_DIR.mkdir(exist_ok=True)
    sheet.to_csv(GOLD, index=False, encoding="utf-8-sig")  # BOM so Excel reads UTF-8
    print(f"wrote {len(sheet)} rows to {GOLD}\n{sheet['label_sub'].str.split('/').str[0].value_counts()}")


# ---------- score ----------
def parse_gold(row: pd.Series) -> dict:
    g = {}
    for f in SINGLE:
        v = str(row[f]).strip().lower() if pd.notna(row[f]) else ""
        if f == "money_lost":
            g[f] = {"yes": True, "true": True, "no": False, "false": False, "": None}[v]
        else:
            g[f] = v or None
    for f in LISTS:
        v = row[f] if pd.notna(row[f]) else ""
        g[f] = [x.strip() for x in str(v).split(";") if x.strip()]
    return g


def validate(gold: dict, rid) -> None:
    for f in SINGLE + LISTS:
        ok = allowed_values(f)
        if ok is None:
            continue
        values = gold[f] if isinstance(gold[f], list) else [gold[f]]
        bad = [v for v in values if v is not None and v not in ok]
        if bad:
            sys.exit(f"row id={rid}: {f} has {bad}; allowed: {sorted(ok, key=str)}")


def norm_platform(name: str) -> str:
    """'SBI Bank' == 'sbi', 'sharehash app' == 'sharehash', 'whats app' == 'whatsapp':
    the same platform written with or without a generic suffix or space."""
    words = str(name).lower().split()
    while len(words) > 1 and words[-1] in {"bank", "app", "application", "apps"}:
        words = words[:-1]
    return "".join(words)


def norm_items(field: str, items: list) -> set:
    return {norm_platform(x) for x in items} if field == "platforms" else set(items)


def score(gold: list[dict], pred: list[dict]) -> str:
    out = []
    any_halluc = 0
    rows_halluc = [False] * len(gold)
    out.append(f"{'field':32} {'acc':>6} {'halluc':>7} {'missed':>7}   (n gold-empty / n gold-filled)")
    for f in SINGLE:
        acc = sum(g[f] == p[f] for g, p in zip(gold, pred)) / len(gold)
        empty = [(i, p) for i, (g, p) in enumerate(zip(gold, pred)) if g[f] is None]
        filled = [(g, p) for g, p in zip(gold, pred) if g[f] is not None]
        halluc = sum(p[f] is not None for _, p in empty)
        for i, p in empty:
            if p[f] is not None:
                rows_halluc[i] = True
        for i, (g, p) in enumerate(zip(gold, pred)):
            if g[f] is not None and p[f] is not None and g[f] != p[f]:
                rows_halluc[i] = True  # a wrong value is also an unsupported fact
        missed = sum(p[f] is None for g, p in filled)
        out.append(f"{f:32} {acc:6.1%} {halluc / max(1, len(empty)):7.1%} "
                   f"{missed / max(1, len(filled)):7.1%}   ({len(empty)} / {len(filled)})")
    out.append("")
    out.append(f"{'field':32} {'P':>6} {'R':>6} {'F1':>6}   (gold items / predicted items)")
    for f in LISTS:
        tp = n_pred = n_gold = 0
        for i, (g, p) in enumerate(zip(gold, pred)):
            gs, ps = norm_items(f, g[f]), norm_items(f, p[f])
            tp += len(gs & ps)
            n_pred += len(ps)
            n_gold += len(gs)
            if ps - gs:
                rows_halluc[i] = True
        P = tp / n_pred if n_pred else 0.0
        R = tp / n_gold if n_gold else 0.0
        F = 2 * P * R / (P + R) if P + R else 0.0
        out.append(f"{f:32} {P:6.1%} {R:6.1%} {F:6.1%}   ({n_gold} / {n_pred})")
    any_halluc = sum(rows_halluc)
    out.append("")
    out.append(f"rows with >=1 unsupported fact: {any_halluc}/{len(gold)} ({any_halluc / len(gold):.1%})")
    return "\n".join(out)


def cmd_score(args) -> None:
    from app.services.extract import extract_facts

    config.OLLAMA_MODEL = args.model
    sheet = pd.read_csv(GOLD, encoding="utf-8-sig")
    sheet = sheet[sheet["done"].astype(str).str.strip().str.lower() == "y"]
    if sheet.empty:
        sys.exit("no rows marked done=y yet")
    gold = []
    for _, row in sheet.iterrows():
        g = parse_gold(row)
        validate(g, row["id"])
        gold.append(g)

    pred, sources = [], []
    for i, text in enumerate(sheet["text"].fillna(""), 1):
        form = extract_facts(text)
        pred.append(form.text.model_dump())
        sources.append(form.source)
        if i % 10 == 0:
            print(f"  {i}/{len(sheet)}", flush=True)

    tag = args.model.replace(":", "-").replace("/", "-")
    pd.DataFrame([{"id": rid, "source": s, **{f: (";".join(map(str, p[f])) if isinstance(p[f], list)
                                                 else p[f]) for f in SINGLE + LISTS}}
                  for rid, s, p in zip(sheet["id"], sources, pred)]).to_csv(
        OUT_DIR / f"facts_pred_{tag}.csv", index=False)
    text = (f"fact form eval | model={args.model} | {len(gold)} hand-labelled VAL rows | "
            f"LLM failures: {sources.count('regex_only')}\n\n" + score(gold, pred))
    (OUT_DIR / f"facts_report_{tag}.txt").write_text(text, encoding="utf-8")
    print(text)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--n", type=int, default=100)
    s = sub.add_parser("score")
    s.add_argument("--model", default=config.OLLAMA_MODEL)
    args = p.parse_args()
    {"sample": cmd_sample, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    main()
