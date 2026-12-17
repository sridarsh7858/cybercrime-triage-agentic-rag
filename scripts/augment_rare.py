"""Train-only augmentation for small, low-F1 classes (LLM paraphrase via local Ollama).

Why only these classes: the learning curve (baselines/learning_curve.txt) shows more data
helps only rare classes; per-class F1 shows some small classes are fine (matrimonial 0.41,
crypto 0.54) and some big ones are bad from label overlap (vishing, impersonation), which
more copies would not fix. So we augment classes that are BOTH small and low-F1.

Excluded on purpose: cyber_terrorism + cyber_trafficking. A read of real train rows shows
they are mostly loan-app blackmail / sextortion / phishing, i.e. label noise; paraphrasing
them would multiply the noise.

Rules (keep the eval honest):
- sources are TRAIN rows only, the label is copied from the real source row
- each copy keeps the source's group_id, so it can never leak across splits
- per class target = min(TARGET_CAP, MAX_MULT x original count)
- copies are normalised like the real rows (lowercase, no punctuation, no digits)
- dropped: refusals, < 5 words, exact duplicates, near-copies of the source (Jaccard >= 0.9)

Output (data/i4c_cyberguard/augmented/):
  aug_rows.csv     the new rows only (resumable: rerun continues where it stopped)
  labeled_aug.csv  labeled.csv + aug rows       split_aug.csv  split.csv + aug ids as train
  report.txt       counts per class

Usage: uv run python scripts/augment_rare.py [--limit N]   (N = max new rows per class, for a dry run)
"""
from __future__ import annotations

import argparse
import math
import re
import time

import ollama
import pandas as pd

from clean_i4c import normalise

DATA_DIR = __import__("pathlib").Path("data/i4c_cyberguard")
OUT_DIR = DATA_DIR / "augmented"
MODEL = "llama3.2"
SEED = 42
TARGET_CAP, MAX_MULT = 500, 4
AUG_ID_BASE = 10_000_000
CLASSES = [
    "ransomware/general", "hacking/website_defacement", "hacking/damage_tampering",
    "social_media_crime/email_crime", "financial_fraud/bec",
    "social_media_crime/provocative_speech", "online_gambling/general",
    # added 2026-12-10 (round 2): other small classes with mid/low F1
    "social_media_crime/matrimonial_fraud", "hacking/email_hacking", "cryptocurrency_crime/general",
]
# Never paraphrased: csam, rape_gang_rape_content, sexually_explicit_act, sexually_obscene_material
# (no generation of sexual-abuse content), cyber_terrorism + cyber_trafficking (label noise).
STYLES = {
    "para_en": "Rewrite this cybercrime complaint in different words, in simple Indian English, "
               "as the victim would write it. Keep every fact the same (what happened, which app, "
               "bank, platform or method). Do not add new facts.",
    "para_hinglish": "Rewrite this cybercrime complaint in Hinglish (Hindi written in Roman letters, "
                     "mixed with English words), as the victim would write it. Keep every fact the "
                     "same (what happened, which app, bank, platform or method). Do not add new facts.",
}
# Source filter: only label-consistent rows are paraphrased (many rows in these classes are
# really loan-app blackmail / sextortion / phishing). Copying those would multiply label noise.
SOURCE_RULES = {
    "ransomware/general": r"ransom|encrypt|decrypt|djvu|extension",
    "hacking/website_defacement": r"website|web site|webpage|domain|wordpress|deface|homepage|portal|\bsite\b",
    "hacking/damage_tampering": r"\bdata\b|\bfiles?\b|server|computer|\bsystem\b|laptop|\bpc\b|delet|tamper|software|database",
    "social_media_crime/email_crime": r"\bemail|\bmails?\b|gmail|e mail|inbox|yahoo|outlook",
    "financial_fraud/bec": r"email|\bmails?\b|invoice|vendor|supplier|business|dealer|export|import|bank details",
    "social_media_crime/provocative_speech": r"religio|hindu|muslim|caste|communal|hate|derogatory|objectionable|"
                                             r"insult|\bgods?\b|community|riot|flag|provocat|tweet|comment",
    "online_gambling/general": r"gambl|betting|\bbets?\b|casino|rummy|satta|teen patti|\bgames?\b|gaming|ludo|"
                               r"aviator|colou?r prediction|fantasy",
    "social_media_crime/matrimonial_fraud": r"matrimon|shaadi|shadi|jeevansathi|marriage|marry|rishta|\bbride|groom",
    "hacking/email_hacking": r"(gmail|email|e mail|mail id|yahoo|outlook|hotmail).*(hack|password|access|login|recover)|"
                             r"(hack|password|login).*(gmail|email|e mail|mail id|yahoo|outlook|hotmail)",
    "cryptocurrency_crime/general": r"crypto|bitcoin|usdt|binance|ethereum|blockchain|\bcoins?\b|token|mining",
}
EXCLUDE = r"loan app|loan application|cash advance|instant loan|loan apps"
MAX_COPIES_PER_SOURCE = 6
REFUSAL = re.compile(r"\b(i can ?not|i can't|i cannot|as an ai|i'm unable|i am unable|sorry|"
                     r"i won't|here is|here's|rewritten)\b")


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\d+", " ", normalise(text))).strip()


def jaccard(a: str, b: str) -> float:
    x, y = set(a.split()), set(b.split())
    return len(x & y) / max(1, len(x | y))


def paraphrase(client, src: str, style: str, seed: int) -> str:
    src = " ".join(src.split()[:220])
    r = client.chat(model=MODEL, options={"temperature": 0.8, "seed": seed, "num_predict": 400},
                    messages=[{"role": "system", "content": STYLES[style] +
                               " Reply with the rewritten complaint only, no preface."},
                              {"role": "user", "content": src}])
    return r["message"]["content"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    OUT_DIR.mkdir(exist_ok=True)

    df = pd.read_csv(DATA_DIR / "labeled.csv", dtype={"text": str, "text_norm": str})
    split = pd.read_csv(DATA_DIR / "split.csv")
    train = df.merge(split, on="id")
    train = train[(train["split"] == "train") & ~train["is_synthetic"]]

    path = OUT_DIR / "aug_rows.csv"
    done = pd.read_csv(path) if path.exists() else pd.DataFrame()
    rows = done.to_dict("records")
    seen = set(train["text_norm"]) | set(done.get("text_norm", []))
    client = ollama.Client()
    t_start = time.time()

    for lab in CLASSES:
        all_src = train[train["label_sub"] == lab]
        ok = (all_src["text_norm"].str.contains(SOURCE_RULES[lab], regex=True)
              & ~all_src["text_norm"].str.contains(EXCLUDE, regex=True))
        src = all_src[ok].sample(frac=1.0, random_state=SEED)
        n_orig, n = len(all_src), len(src)
        need = min(TARGET_CAP, MAX_MULT * n_orig) - n_orig
        need = min(need, MAX_COPIES_PER_SOURCE * n)
        print(f"{lab}: {n}/{n_orig} rows pass the source filter, target +{need}", flush=True)
        if args.limit is not None:
            need = min(need, args.limit)
        have = sum(r["label_sub"] == lab for r in rows)
        attempts = sum(r.get("label_sub") == lab for r in rows)
        k = attempts  # resume position in the source cycle
        max_tries = need * 2 + have
        while have < need and k < max_tries:
            s = src.iloc[k % n]
            style = "para_en" if (k // n) % 2 == 0 else "para_hinglish"
            k += 1
            try:
                raw = paraphrase(client, s["text_norm"], style, SEED + k)
            except Exception as e:  # noqa: BLE001
                print("ollama error:", e, flush=True)
                continue
            txt = clean(raw)
            if (len(txt.split()) < 5 or REFUSAL.search(txt) or txt in seen
                    or jaccard(txt, s["text_norm"]) >= 0.9):
                continue
            seen.add(txt)
            have += 1
            rows.append({
                "id": AUG_ID_BASE + len(rows), "src_id": int(s["id"]), "aug_method": style,
                "label_cat": s["label_cat"], "label_sub": lab, "group_id": s["group_id"],
                "text": txt, "text_norm": txt, "n_words": len(txt.split()),
                "is_catch_all": s["is_catch_all"], "is_boilerplate": False,
                "is_synthetic": False, "is_augmented": True,
            })
            if len(rows) % 25 == 0:
                pd.DataFrame(rows).to_csv(path, index=False)
                print(f"{len(rows)} rows | {lab} {have}/{need} | {time.time() - t_start:.0f}s",
                      flush=True)
        pd.DataFrame(rows).to_csv(path, index=False)
        print(f"done {lab}: +{have} (orig {n_orig}, clean sources {n})", flush=True)

    aug = pd.DataFrame(rows)
    aug.to_csv(path, index=False)
    full = pd.concat([df.assign(is_augmented=False), aug.drop(columns=["src_id", "aug_method"])],
                     ignore_index=True)
    full.to_csv(DATA_DIR / "labeled_aug.csv", index=False)
    pd.concat([split, pd.DataFrame({"id": aug["id"], "split": "train"})]).to_csv(
        DATA_DIR / "split_aug.csv", index=False)

    rep = train[train["label_sub"].isin(CLASSES)]["label_sub"].value_counts().rename("orig").to_frame()
    rep["added"] = aug["label_sub"].value_counts()
    rep["total"] = rep["orig"] + rep["added"].fillna(0).astype(int)
    rep["clean_sources"] = [int(((train["label_sub"] == l) & train["text_norm"].str.contains(SOURCE_RULES[l])
                                  & ~train["text_norm"].str.contains(EXCLUDE)).sum()) for l in rep.index]
    rep["en"] = aug[aug["aug_method"] == "para_en"]["label_sub"].value_counts()
    rep["hinglish"] = aug[aug["aug_method"] == "para_hinglish"]["label_sub"].value_counts()
    txt = (f"model {MODEL} | {len(aug)} augmented TRAIN rows | {time.time() - t_start:.0f}s\n\n"
           + rep.fillna(0).astype(int).to_string() + "\n")
    (OUT_DIR / "report.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
