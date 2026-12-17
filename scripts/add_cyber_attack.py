"""Dataset v2: add the "Cyber Attack / Dependent Crimes" category back (14 categories, 36 sub-types).

Why: comparability with the IIT-K paper (arXiv 2412.16614), which kept this category. Our v1 data
excluded it because the profiling showed it is 100% synthetic (LLM-written English, the only rows
with punctuation). v2 keeps it as its own category so results can be reported BOTH ways:
with it (comparable to IIT-K) and without it (honest real-complaint score).

What it does (v1 files stay untouched, all earlier results remain valid):
- labels the 4,869 Cyber Attack rows: label_cat "cyber_attack", label_sub "cyber_attack/<sub>" (7 subs)
- splits ONLY those rows, stratified by sub-type, into train/val/test with the same proportions as v1
  (72.6 / 13.7 / 13.7). They fall in just 5 near-duplicate groups, so a group-aware split is not
  possible; this is a random split, the same as IIT-K's. Their scores are therefore optimistic and are
  always reported separately.
- every v1 row keeps its v1 split, so v1 and v2 numbers on the real rows are directly comparable.
- the 4 synthetic "Crime Against Women & Children" rows stay excluded (too few).

Output: data/i4c_cyberguard/labeled_v2.csv, split_v2.csv, v2_report.txt
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

D = Path("data/i4c_cyberguard")
SEED = 42
SUB_IDS = {
    "Hacking/Defacement": "hacking_defacement",
    "Ransomware Attack": "ransomware_attack",
    "Tampering with computer source documents": "tampering_source_documents",
    "Denial of Service (DoS)/Distributed Denial of Service (DDOS) attacks": "dos_ddos",
    "Malware Attack": "malware",
    "SQL Injection": "sql_injection",
    "Data Breach/Theft": "data_breach_theft",
}


def main() -> None:
    df = pd.read_csv(D / "labeled.csv", dtype={"text": str, "text_norm": str})
    split = pd.read_csv(D / "split.csv")
    ca = df[df["category"].eq("Cyber Attack/ Dependent Crimes") & df["sub_category"].isin(SUB_IDS)].copy()
    ca["label_cat"] = "cyber_attack"
    ca["label_sub"] = "cyber_attack/" + ca["sub_category"].map(SUB_IDS)
    ca["pool"] = "eval_v2_synthetic"

    frac_val = (split["split"] == "val").mean()
    frac_test = (split["split"] == "test").mean()
    tr, rest = train_test_split(ca, test_size=frac_val + frac_test, stratify=ca["label_sub"], random_state=SEED)
    va, te = train_test_split(rest, test_size=frac_test / (frac_val + frac_test), stratify=rest["label_sub"],
                              random_state=SEED)
    ca_split = pd.concat([pd.DataFrame({"id": tr["id"], "split": "train"}),
                          pd.DataFrame({"id": va["id"], "split": "val"}),
                          pd.DataFrame({"id": te["id"], "split": "test"})])

    v2 = pd.concat([df[df["id"].isin(split["id"])], ca], ignore_index=True)
    split_v2 = pd.concat([split, ca_split], ignore_index=True)
    assert split_v2["id"].is_unique and set(split_v2["id"]) == set(v2["id"])
    v2.to_csv(D / "labeled_v2.csv", index=False)
    split_v2.to_csv(D / "split_v2.csv", index=False)

    m = v2.merge(split_v2, on="id")
    lines = [f"v2 rows {len(v2):,} (v1 {len(split):,} + cyber_attack {len(ca):,}) | "
             f"{m['label_cat'].nunique()} categories, {m['label_sub'].nunique()} sub-types", "",
             "split sizes:", m["split"].value_counts().to_string(), "",
             "cyber_attack rows per sub-type and split:",
             pd.crosstab(ca["label_sub"], ca["id"].map(ca_split.set_index("id")["split"])).to_string()]
    (D / "v2_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
