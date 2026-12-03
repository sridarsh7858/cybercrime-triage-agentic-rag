"""The Phase 2 label taxonomy for the I4C CyberGuard data (C1 step 2, also used by C7/C8).

Every raw (category, sub_category) pair in clean.csv maps to a stable id:
    label_cat = "financial_fraud"          (category level, ~13 classes)
    label_sub = "financial_fraud/upi"      (sub-category level)

Why ids instead of the raw strings: the raw names lost their punctuation
upstream ("Hacking Damage to computercomputer system etc"), and the playbook
mapping (C8) needs keys that will not change.

Decisions (see docs/notes or the paper's data section):
  * Real rows -> REAL_MAP.  Any raw pair missing from it is an error, so a new
    or renamed class can never slip through silently.
  * Tiny / overlapping real sub-classes are merged here:
      - "Tampering with computer source documents" (64) + "Damage to computer
        computer systems etc" (138) -> hacking/damage_tampering
      - "EMail Phishing" (202) + "Impersonating Email" (54) + "Intimidating
        Email" (40) -> social_media_crime/email_crime
      - "Report Unlawful Content" (1 row, separatist speech) ->
        social_media_crime/provocative_speech
  * Synthetic rows (LLM text, see clean_i4c.py) -> excluded entirely; their
    labels are random with respect to their text (see note below).
  * "other_cyber_crime" is a real catch-all (shopping scams, loan-app
    harassment, sextortion, ...). We keep it because the real system must
    predict it, but metrics are reported both with and without it
    (CATCH_ALL_CATS).
"""

from __future__ import annotations

# ---- real rows: (raw category, raw sub_category) -> (label_cat, label_sub) ----
_FIN = "Online Financial Fraud"
_SOC = "Online and Social Media Related Crime"
_HACK = "Hacking Damage to computercomputer system etc"

REAL_MAP: dict[tuple[str, str], str] = {
    # financial fraud
    (_FIN, "UPI Related Frauds"): "financial_fraud/upi",
    (_FIN, "DebitCredit Card FraudSim Swap Fraud"): "financial_fraud/card_sim_swap",
    (_FIN, "Internet Banking Related Fraud"): "financial_fraud/internet_banking",
    (_FIN, "Fraud CallVishing"): "financial_fraud/vishing",
    (_FIN, "EWallet Related Fraud"): "financial_fraud/ewallet",
    (_FIN, "DematDepository Fraud"): "financial_fraud/demat",
    (_FIN, "Business Email CompromiseEmail Takeover"): "financial_fraud/bec",
    # online & social media crime
    (_SOC, "Cyber Bullying Stalking Sexting"): "social_media_crime/bullying_stalking_sexting",
    (_SOC, "FakeImpersonating Profile"): "social_media_crime/fake_profile",
    (_SOC, "Profile Hacking Identity Theft"): "social_media_crime/profile_hacking_identity_theft",
    (_SOC, "Cheating by Impersonation"): "social_media_crime/cheating_by_impersonation",
    (_SOC, "Online Job Fraud"): "social_media_crime/job_fraud",
    (_SOC, "Provocative Speech for unlawful acts"): "social_media_crime/provocative_speech",
    (_SOC, "Online Matrimonial Fraud"): "social_media_crime/matrimonial_fraud",
    (_SOC, "EMail Phishing"): "social_media_crime/email_crime",
    (_SOC, "Impersonating Email"): "social_media_crime/email_crime",
    (_SOC, "Intimidating Email"): "social_media_crime/email_crime",
    ("Report Unlawful Content", "Against Interest of sovereignty or integrity of India"):
        "social_media_crime/provocative_speech",
    # hacking
    (_HACK, "Unauthorised AccessData Breach"): "hacking/unauthorised_access_data_breach",
    (_HACK, "Email Hacking"): "hacking/email_hacking",
    (_HACK, "Damage to computer computer systems etc"): "hacking/damage_tampering",
    (_HACK, "Tampering with computer source documents"): "hacking/damage_tampering",
    (_HACK, "Website DefacementHacking"): "hacking/website_defacement",
    # single-sub-category classes
    ("Any Other Cyber Crime", "Other"): "other_cyber_crime/general",
    ("Cryptocurrency Crime", "Cryptocurrency Fraud"): "cryptocurrency_crime/general",
    ("Online Gambling Betting", "Online Gambling Betting"): "online_gambling/general",
    ("Online Cyber Trafficking", "Online Trafficking"): "cyber_trafficking/general",
    ("Cyber Terrorism", "Cyber Terrorism"): "cyber_terrorism/general",
    ("Ransomware", "Ransomware"): "ransomware/general",
    # sexual-content classes (raw sub_category was null; clean_i4c.py filled "(general)")
    ("Sexually Obscene material", "Sexually Obscene material (general)"):
        "sexually_obscene_material/general",
    ("Sexually Explicit Act", "Sexually Explicit Act (general)"):
        "sexually_explicit_act/general",
    ("Child Pornography CPChild Sexual Abuse Material CSAM",
     "Child Pornography CPChild Sexual Abuse Material CSAM (general)"): "csam/general",
    ("RapeGang Rape RGRSexually Abusive Content",
     "RapeGang Rape RGRSexually Abusive Content (general)"): "rape_gang_rape_content/general",
}

# ---- synthetic rows: ALL excluded ----
# Checked 2026-12-02: the 4,873 synthetic rows are only 5 near-duplicate text
# templates, and each template is spread ~evenly over all 10 synthetic labels
# (Ransomware Attack, SQL Injection, DoS, ...). No "Ransomware Attack" text even
# contains "ransom". The labels carry zero signal, so these rows are dropped
# entirely: not for test, and not for training augmentation either.

CATCH_ALL_CATS = {"other_cyber_crime"}

# A real class smaller than this cannot be evaluated reliably (~15% test split
# would leave < 8 examples). build_labels.py fails if any class is below it.
MIN_CLASS_SIZE = 50


def cat_of(label_sub: str) -> str:
    return label_sub.split("/", 1)[0]
