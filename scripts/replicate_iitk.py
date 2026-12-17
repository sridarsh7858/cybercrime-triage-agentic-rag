"""Replicate the dataset of the IIT-K paper (arXiv 2412.16614) for a head-to-head comparison.

Their recipe, reproduced exactly from the hackathon files (data/i4c_cyberguard/train.csv, test.csv):
  TRAIN = train.csv, drop empty texts, drop exact duplicate rows, drop "Report Unlawful Content" (1 row)
          -> 85,875 rows, 14 categories; every per-category count matches their Table IV.
  VAL   = 20 % of TRAIN (stratified random), as in the paper.
  TEST  = test.csv with the same cleaning, minus "Crime Against Women & Children" (4 rows, absent in train).
Category level only (their task): label_cat = label_sub = the category id, so both heads of
finetune.py predict the same 14 classes (use the cat_* or sub_* columns, they are the same task).

Deliberately NOT done (to stay faithful to their protocol): near-duplicate removal, group-aware split,
removal of the synthetic Cyber Attack rows. The report counts the train/test text overlap (leakage).
Text: our normalise() (lowercase, punctuation stripped); digits are already removed in the source.
Their stopword removal / lemmatisation was for the classic-ML baselines and is skipped for the transformer.

Output: data/i4c_cyberguard/labeled_iitk.csv, split_iitk.csv, iitk_report.txt
Train:  uv run python scripts/finetune.py --data iitk     (or train_until_done.ps1 -Data iitk)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clean_i4c import normalise  # noqa: E402

D = Path("data/i4c_cyberguard")
SEED = 42
CAT_IDS = {
    "Online Financial Fraud": "financial_fraud",
    "Online and Social Media Related Crime": "social_media_crime",
    "Any Other Cyber Crime": "other_cyber_crime",
    "Cyber Attack/ Dependent Crimes": "cyber_attack",
    "Sexually Obscene material": "sexually_obscene_material",
    "Hacking  Damage to computercomputer system etc": "hacking",
    "Sexually Explicit Act": "sexually_explicit_act",
    "Cryptocurrency Crime": "cryptocurrency_crime",
    "Online Gambling  Betting": "online_gambling",
    "Child Pornography CPChild Sexual Abuse Material CSAM": "csam",
    "RapeGang Rape RGRSexually Abusive Content": "rape_gang_rape_content",
    "Online Cyber Trafficking": "cyber_trafficking",
    "Cyber Terrorism": "cyber_terrorism",
    "Ransomware": "ransomware",
}
PAPER_TRAIN_COUNTS = {"financial_fraud": 52496, "social_media_crime": 12076, "other_cyber_crime": 10811,
                      "cyber_attack": 3608, "sexually_obscene_material": 1764, "hacking": 1709,
                      "sexually_explicit_act": 1489, "cryptocurrency_crime": 473, "online_gambling": 444,
                      "csam": 357, "rape_gang_rape_content": 248, "cyber_trafficking": 183,
                      "cyber_terrorism": 161, "ransomware": 56}


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna(subset=["crimeaditionalinfo"]).drop_duplicates()
    df = df[df["category"].isin(CAT_IDS)].copy()
    df["label_cat"] = df["category"].map(CAT_IDS)
    df["label_sub"] = df["label_cat"]
    df["text_norm"] = df["crimeaditionalinfo"].astype(str).map(normalise)
    return df


def main() -> None:
    tr = clean(pd.read_csv(D / "train.csv"))
    te = clean(pd.read_csv(D / "test.csv"))
    counts = tr["label_cat"].value_counts().to_dict()
    assert len(tr) == 85875 and counts == PAPER_TRAIN_COUNTS, "does not match the paper's Table IV"

    tr_part, va_part = train_test_split(tr, test_size=0.2, stratify=tr["label_cat"], random_state=SEED)
    tr_part, va_part, te = tr_part.assign(split="train"), va_part.assign(split="val"), te.assign(split="test")
    allr = pd.concat([tr_part, va_part, te], ignore_index=True)
    allr.insert(0, "id", range(1, len(allr) + 1))
    cols = ["id", "category", "sub_category", "crimeaditionalinfo", "text_norm", "label_cat", "label_sub"]
    allr[cols].to_csv(D / "labeled_iitk.csv", index=False)
    allr[["id", "split"]].to_csv(D / "split_iitk.csv", index=False)

    train_texts = set(allr.loc[allr["split"] == "train", "text_norm"])
    for s in ["val", "test"]:
        part = allr[allr["split"] == s]
        leak = part["text_norm"].isin(train_texts).mean()
        print(f"{s}: {len(part):,} rows, {leak:.1%} have a text identical to a train text")
    lines = [f"IIT-K replication: train file cleaned = {len(tr):,} rows (paper: 85,875), counts match Table IV",
             f"split: train {len(tr_part):,} / val {len(va_part):,} (20% stratified) / test {len(te):,}",
             "", "test leakage (text identical to a TRAIN text): "
             f"{allr[allr.split == 'test']['text_norm'].isin(train_texts).mean():.1%}",
             "", "per category (train file / test file):",
             pd.concat([tr["label_cat"].value_counts(), te["label_cat"].value_counts()], axis=1,
                       keys=["train_file", "test_file"]).to_string()]
    (D / "iitk_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
