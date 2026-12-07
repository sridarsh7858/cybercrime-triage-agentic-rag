"""The fixed label menu the LLM must choose from (C7).

29 sub-category ids (label_sub) grouped into 13 categories (label_cat). The ids
are the same ones scripts/i4c_taxonomy.py assigns to the dataset; a unit test
checks that the two lists never drift apart.

The descriptions are written by hand from the NCRP category names and what each
class covers. They are NOT copied from complaint texts, so no test data leaks
into the prompt. Keep each one to one line: the 3B model reads all of them in
every prompt.

Order matters a little: the prompt lists labels in this order, and the
catch-all (other_cyber_crime/general) goes last on purpose.
"""

from __future__ import annotations

CATCH_ALL = "other_cyber_crime/general"

# ---- categories (used by the two-step classifier) ----
CATEGORIES: dict[str, str] = {
    "financial_fraud": "Money lost or stolen through a payment channel: UPI, card, net banking, "
                       "e-wallet, fraud phone call, demat/trading account or business email.",
    "social_media_crime": "Crimes on social media, messaging apps or email: harassment, stalking, "
                          "fake or hacked profiles, impersonation to cheat, fake jobs, matrimonial "
                          "fraud, hate or provocative posts, phishing or threatening emails.",
    "hacking": "Someone broke into or damaged a computer, phone, account, server or website "
               "(unauthorised access, data breach, email hacking, tampering, website defacement).",
    "cryptocurrency_crime": "Fraud involving cryptocurrency (bitcoin, USDT, crypto exchanges, "
                            "crypto investment or mining schemes).",
    "online_gambling": "Online betting, gambling, lottery or colour-prediction / money-doubling games.",
    "ransomware": "Malware encrypted or locked the victim's files or device and a ransom is demanded.",
    "cyber_trafficking": "Online trafficking: buying or selling people, forced labour or sex trade, "
                         "or illegal goods (drugs, arms, wildlife) through online channels.",
    "cyber_terrorism": "Terror threats or terror-related content online: threats of attacks or "
                       "killings linked to terror groups, attacks on critical infrastructure.",
    "sexually_obscene_material": "Obscene or pornographic material published or circulated online "
                                 "(porn sites, obscene posts or messages), not of the victim.",
    "sexually_explicit_act": "Sexually explicit images or videos of a person (nude, morphed or "
                             "recorded) shared or threatened to be shared, including sextortion.",
    "csam": "Sexual content involving a child (anyone under 18).",
    "rape_gang_rape_content": "Content showing or describing rape, gang rape or sexual assault.",
    "other_cyber_crime": "Any other cyber crime that fits none of the categories above "
                         "(e.g. online shopping or seller fraud, loan-app harassment).",
}

# ---- sub-categories: id -> one-line description ----
LABELS: dict[str, str] = {
    # financial fraud
    "financial_fraud/upi": "Money lost through UPI apps (Google Pay, PhonePe, Paytm UPI, BHIM): "
                           "fake collect requests, QR-code scams, unauthorised UPI transfers.",
    "financial_fraud/card_sim_swap": "Debit or credit card fraud (card details, CVV or OTP misused, "
                                     "unauthorised card transactions) or SIM swap / duplicate SIM.",
    "financial_fraud/internet_banking": "Unauthorised net-banking transactions or bank account debits, "
                                        "often after a fake bank / KYC-update link or message.",
    "financial_fraud/vishing": "Fraud phone call: caller poses as bank, customer care or an official "
                               "and tricks the victim into sharing OTP / details or paying.",
    "financial_fraud/ewallet": "Fraud on e-wallets (Paytm wallet, Amazon Pay, MobiKwik, PhonePe "
                               "wallet), wallet KYC scams, wallet balance stolen.",
    "financial_fraud/demat": "Fraud with shares, stock trading, demat or depository accounts, "
                             "including fake trading / investment platforms.",
    "financial_fraud/bec": "Business email compromise: a fake or taken-over email of a boss, vendor "
                           "or company asks for a payment to the fraudster's account.",
    # social media crime
    "social_media_crime/bullying_stalking_sexting": "Online harassment, abuse, threats, stalking or "
                                                    "unwanted sexual messages to the victim.",
    "social_media_crime/fake_profile": "A fake profile impersonating the victim or someone else "
                                       "was created on social media or a messaging app.",
    "social_media_crime/profile_hacking_identity_theft": "The victim's social media account was "
                                                         "hacked or their identity / ID documents misused.",
    "social_media_crime/cheating_by_impersonation": "Someone pretends to be a friend, relative, "
                                                    "officer or other person to cheat the victim of money.",
    "social_media_crime/job_fraud": "Fake job offer, part-time task or work-from-home job that takes "
                                    "registration fees or deposits.",
    "social_media_crime/provocative_speech": "Posts or messages inciting violence, hatred, communal "
                                             "tension or acts against the nation.",
    "social_media_crime/matrimonial_fraud": "Cheated by someone met on a matrimonial or dating site "
                                            "or app.",
    "social_media_crime/email_crime": "Phishing email, email impersonating someone, or threatening / "
                                      "intimidating email.",
    # hacking
    "hacking/unauthorised_access_data_breach": "Someone accessed the victim's device, phone, "
                                               "WhatsApp or data without permission, or data was leaked.",
    "hacking/email_hacking": "The victim's email account was hacked or taken over.",
    "hacking/damage_tampering": "Computer systems damaged, data deleted or altered, or source code / "
                                "electronic documents tampered with.",
    "hacking/website_defacement": "A website or server was hacked, defaced or taken down.",
    # single-sub-category classes
    "cryptocurrency_crime/general": CATEGORIES["cryptocurrency_crime"],
    "online_gambling/general": CATEGORIES["online_gambling"],
    "ransomware/general": CATEGORIES["ransomware"],
    "cyber_trafficking/general": CATEGORIES["cyber_trafficking"],
    "cyber_terrorism/general": CATEGORIES["cyber_terrorism"],
    "sexually_obscene_material/general": CATEGORIES["sexually_obscene_material"],
    "sexually_explicit_act/general": CATEGORIES["sexually_explicit_act"],
    "csam/general": CATEGORIES["csam"],
    "rape_gang_rape_content/general": CATEGORIES["rape_gang_rape_content"],
    # catch-all last
    CATCH_ALL: CATEGORIES["other_cyber_crime"],
}

LABEL_IDS: list[str] = list(LABELS)


def cat_of(label: str) -> str:
    return label.split("/", 1)[0]


def subs_of(category: str) -> list[str]:
    """Sub-category ids of one category, in menu order."""
    return [l for l in LABEL_IDS if cat_of(l) == category]


def menu(labels: list[str] | None = None) -> str:
    """The label list as it goes into the prompt: one 'id: description' per line."""
    return "\n".join(f"- {l}: {LABELS[l]}" for l in (labels or LABEL_IDS))


def category_menu() -> str:
    return "\n".join(f"- {c}: {d}" for c, d in CATEGORIES.items())
