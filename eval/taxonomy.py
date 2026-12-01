"""The label space, and the mapping from free-text classifications onto it.

The pipeline's Node E emits `threat_classification` as free text ("Phishing /
KYC OTP fraud (vishing)"). The corpus carries a fixed label per complaint
(`sub_category` = "Phishing/Fake Websites"). Scoring one against the other
requires a deterministic, documented normalisation step — otherwise the
reported accuracy is really a measure of how the grader felt that day.

Normalisation runs in two stages:

  1. ALIAS MATCH (high precision, no model). Regex over a hand-built alias
     table. A hit assigns the label outright. This covers the Indian fraud
     vocabulary the corpus labels do not use verbatim: "digital arrest",
     "vishing", "SIM swap", "task-based job scam".

  2. EMBEDDING NEAREST-LABEL (recall). If no alias fires, embed the generated
     text with the SAME embedding model the retriever uses and take the
     cosine-nearest of the 28 canonical label descriptions. Deterministic and
     reproducible; no LLM judge, so no judge bias enters the headline number.

A prediction that stage 2 resolves below MIN_SIMILARITY is recorded as
UNMAPPED rather than being forced onto a label. Unmapped predictions count as
errors in accuracy (they are, operationally — the report did not name a
routable category) but are reported separately so the paper can distinguish
"classified wrongly" from "classified in words the taxonomy does not cover".
"""

from __future__ import annotations

import re
from functools import lru_cache

UNMAPPED = "__unmapped__"

# Below this cosine similarity we refuse to guess. Calibrated so that clearly
# on-topic phrasings resolve while "Undetermined" and greeting output do not.
MIN_SIMILARITY = 0.55

# ---------------------------------------------------------------------------
# The corpus label space: 7 primary categories, 28 sub-categories.
# Read off the ChromaDB metadata; see eval/README.md for the query.
# ---------------------------------------------------------------------------
SUB_TO_PRIMARY: dict[str, str] = {
    # E-Commerce & Job Fraud
    "Education/Course Scams": "E-Commerce & Job Fraud",
    "Fake Job Offers": "E-Commerce & Job Fraud",
    "Fake Shopping Websites": "E-Commerce & Job Fraud",
    "Non-Delivery of Goods": "E-Commerce & Job Fraud",
    # Financial Fraud
    "Credit Card Fraud": "Financial Fraud",
    "Cryptocurrency Scams": "Financial Fraud",
    "Investment/Loan Scams": "Financial Fraud",
    "Phishing/Fake Websites": "Financial Fraud",
    "UPI/Payment Fraud": "Financial Fraud",
    # Hacking & Unauthorized Access
    "Account Takeover": "Hacking & Unauthorized Access",
    "Data Breach": "Hacking & Unauthorized Access",
    "Email/Social Media Hacking": "Hacking & Unauthorized Access",
    "Identity Theft": "Hacking & Unauthorized Access",
    # Online Harassment & Threats
    "Blackmail/Sextortion": "Online Harassment & Threats",
    "Cyberbullying": "Online Harassment & Threats",
    "Stalking": "Online Harassment & Threats",
    "Threatening Messages": "Online Harassment & Threats",
    # Others
    "Copyright Violation": "Others",
    "Cyber Defamation": "Others",
    "Miscellaneous": "Others",
    "Online Gambling/Betting": "Others",
    # Ransomware & Malware
    "Ransomware Attack": "Ransomware & Malware",
    "Spyware/Keylogger": "Ransomware & Malware",
    "Virus/Trojan": "Ransomware & Malware",
    # Social Media Crimes
    "Fake Accounts/Impersonation": "Social Media Crimes",
    "Illegal Content Sharing": "Social Media Crimes",
    "Misinformation Spreading": "Social Media Crimes",
    "Morphed Images/Deepfakes": "Social Media Crimes",
}

SUB_CATEGORIES: list[str] = sorted(SUB_TO_PRIMARY)
PRIMARY_CATEGORIES: list[str] = sorted(set(SUB_TO_PRIMARY.values()))

# Random-guess baselines, reportable directly because the corpus is balanced
# (43,000 per primary category; 8,600-14,333 per sub-category).
RANDOM_BASELINE_PRIMARY = 1 / len(PRIMARY_CATEGORIES)   # 0.1429
RANDOM_BASELINE_SUB = 1 / len(SUB_CATEGORIES)           # 0.0357


# ---------------------------------------------------------------------------
# Stage 1: alias table.
#
# Ordered — the first pattern to match wins, so the specific Indian fraud
# archetypes are listed before the broad ones they would otherwise be swallowed
# by. "Digital arrest" is impersonation of police, not a generic threat; a
# task-based job scam is a job offer, not an investment.
# ---------------------------------------------------------------------------
_ALIASES: list[tuple[str, str]] = [
    # --- must precede the broader financial patterns ---
    ("Fake Accounts/Impersonation",
     r"digital arrest|impersonat|posing as|posed as|pretend\w* to be|fake (police|cbi|officer|profile|account)|"
     r"enforcement directorate|narcotics (case|officer)|fake customer care"),
    ("Fake Job Offers",
     r"job (scam|fraud|offer)|employment (scam|fraud)|work[ -]from[ -]home|task[ -]based|prepaid task|"
     r"part[ -]time job|recruitment (scam|fraud)"),
    ("Investment/Loan Scams",
     r"investment|trading (scam|fraud|app)|ponzi|guaranteed return|stock tip|loan app|instant loan|"
     r"predatory lend|recovery agent|ipo alloc"),
    ("Cryptocurrency Scams",
     r"crypto|bitcoin|usdt|ethereum|wallet drain|token scam|blockchain (scam|fraud)"),
    ("UPI/Payment Fraud",
     r"\bupi\b|\bvpa\b|collect request|google ?pay|phonepe|paytm|bhim|qr[ -]code (scam|fraud)|"
     r"unauthoris?ed (payment|debit|transaction)|wallet fraud|payment fraud|\butr\b|\brrn\b"),
    ("Credit Card Fraud",
     r"credit card|debit card|card (fraud|cloning|skimming|not present)|\bcvv\b|\batm\b|card details"),
    ("Phishing/Fake Websites",
     r"phishing|vishing|smishing|\bkyc\b|\botp\b|one[ -]time password|fake (website|link|sms|email|url)|"
     r"spoofed (site|website|email)|credential harvest|fake bank"),
    # --- hacking / access ---
    ("Account Takeover",
     r"account takeover|\bato\b|sim swap|password (changed|reset)|locked out of (my|the) account|"
     r"unauthoris?ed (access|login)|session hijack"),
    ("Email/Social Media Hacking",
     r"(email|gmail|facebook|instagram|whatsapp|social media) (account )?(was )?hack|hacked (my|his|her|their) (email|account)"),
    ("Identity Theft",
     r"identity theft|stolen identity|aadhaar (misuse|fraud)|\bpan\b card (misuse|fraud)|"
     r"loan taken in my name|documents misused"),
    ("Data Breach",
     r"data (breach|leak)|database (leak|dump|exposed)|records (leaked|exposed)|pii (leak|exposed)"),
    # --- malware ---
    ("Ransomware Attack",
     r"ransomware|files (are )?encrypted|ransom (note|demand)|locked my files|\.locky|decryption key"),
    ("Spyware/Keylogger",
     r"spyware|keylogger|stalkerware|screen (share|sharing)|anydesk|teamviewer|quicksupport|remote (access|desktop)"),
    ("Virus/Trojan",
     r"virus|trojan|malware|worm|rootkit|infected (file|device|system)|malicious (apk|attachment)"),
    # --- harassment ---
    ("Blackmail/Sextortion",
     r"sextortion|blackmail|extort|nude (photo|video|call)|intimate (image|video)|threaten\w* to (leak|post|share)"),
    ("Stalking", r"stalk|following me|tracking my (location|movements)|surveil"),
    ("Cyberbullying", r"cyberbull|bully|trolling|abusive (messages|comments)|harass\w* (online|on social)"),
    ("Threatening Messages", r"threat\w* (message|call|sms)|death threat|threatening me|intimidat"),
    # --- social media ---
    ("Morphed Images/Deepfakes", r"deepfake|morph|face ?swap|ai[ -]generated (image|video) of me"),
    ("Misinformation Spreading", r"misinformation|fake news|disinformation|rumou?r"),
    ("Illegal Content Sharing", r"illegal content|csam|child (sexual|abuse)|obscene (content|material)|piracy upload"),
    # --- ecommerce ---
    ("Fake Shopping Websites", r"fake (shopping|e-?commerce|online store)|counterfeit (site|seller)|fraudulent seller"),
    ("Non-Delivery of Goods", r"non[ -]delivery|not delivered|never received (the )?(product|item|order)|paid but no (goods|delivery)"),
    ("Education/Course Scams", r"course scam|fake (university|degree|certificat)|admission (scam|fraud)|coaching scam"),
    # --- others ---
    ("Online Gambling/Betting", r"betting|gambling|casino|rummy|fantasy (sports|league) (scam|fraud)"),
    ("Copyright Violation", r"copyright|piracy|plagiaris|dmca|intellectual property"),
    ("Cyber Defamation", r"defamat|slander|libel|reputation damag"),
]

_COMPILED_ALIASES = [(label, re.compile(pat, re.IGNORECASE)) for label, pat in _ALIASES]

# Phrases the pipeline emits when it explicitly declines to classify. These must
# never be embedded and forced onto a label — they are a distinct outcome.
_ABSTENTIONS = re.compile(
    r"^\s*(undetermined|unknown|n/?a|none|no threat( detected)?|not applicable|unclear)\b",
    re.IGNORECASE,
)

# Canonical descriptions used for the embedding fallback. Richer than the bare
# label so the vector carries the fraud's semantics, not just its name.
_LABEL_DESCRIPTIONS: dict[str, str] = {
    "Education/Course Scams": "fraudulent online course, fake university admission or coaching enrolment scam",
    "Fake Job Offers": "fake job offer, fraudulent recruitment, work-from-home or task-based employment scam",
    "Fake Shopping Websites": "fraudulent e-commerce or online shopping website selling goods that do not exist",
    "Non-Delivery of Goods": "paid for an online order but the goods were never delivered by the seller",
    "Credit Card Fraud": "unauthorised credit or debit card transaction, card cloning, skimming or CVV misuse",
    "Cryptocurrency Scams": "cryptocurrency, bitcoin or digital token investment fraud and wallet draining",
    "Investment/Loan Scams": "fraudulent investment scheme, trading app, ponzi returns or predatory instant loan app",
    "Phishing/Fake Websites": "phishing, vishing or smishing using a fake link, fake bank website, KYC update or OTP theft",
    "UPI/Payment Fraud": "unauthorised UPI, wallet or digital payment debit, fraudulent collect request or QR code",
    "Account Takeover": "attacker gained control of the victim's account, changed the password or performed a SIM swap",
    "Data Breach": "leak or exposure of a database of personal records and confidential data",
    "Email/Social Media Hacking": "victim's email or social media account was hacked and accessed without permission",
    "Identity Theft": "misuse of the victim's identity documents such as Aadhaar or PAN to obtain credit or services",
    "Blackmail/Sextortion": "blackmail or sextortion using intimate images, video calls or threats to leak content",
    "Cyberbullying": "online bullying, trolling and sustained abusive messaging directed at the victim",
    "Stalking": "cyberstalking, persistent unwanted following, monitoring and tracking of the victim online",
    "Threatening Messages": "threatening or intimidating messages and calls sent to the victim",
    "Copyright Violation": "unauthorised copying, piracy or infringement of copyrighted work",
    "Cyber Defamation": "publishing defamatory or false statements online that damage the victim's reputation",
    "Miscellaneous": "cybercrime complaint that does not fit any other specific category",
    "Online Gambling/Betting": "illegal online betting, gambling or fantasy gaming platform fraud",
    "Ransomware Attack": "ransomware encrypted the victim's files and a ransom was demanded to decrypt them",
    "Spyware/Keylogger": "spyware, keylogger or remote-access tool installed to monitor the victim's device",
    "Virus/Trojan": "virus, trojan, worm or malicious application infecting the victim's device",
    "Fake Accounts/Impersonation": "fake profile impersonating a person, bank official or police officer, including digital arrest scams",
    "Illegal Content Sharing": "sharing or distributing illegal, obscene or prohibited content online",
    "Misinformation Spreading": "deliberate spreading of fake news, rumours and misinformation online",
    "Morphed Images/Deepfakes": "morphed photographs or deepfake videos of the victim created and circulated",
}

assert set(_LABEL_DESCRIPTIONS) == set(SUB_TO_PRIMARY), "description table is out of sync with the label space"


def alias_match(text: str) -> str | None:
    """Stage 1. Return a sub-category if an alias pattern fires, else None."""
    for label, pattern in _COMPILED_ALIASES:
        if pattern.search(text):
            return label
    return None


@lru_cache(maxsize=1)
def _label_matrix():
    """Embed the 28 label descriptions once, with the retriever's own model.

    Imported lazily so that `taxonomy` stays usable (for the alias path and the
    label constants) on a machine with no Ollama running.
    """
    import numpy as np
    from langchain_ollama import OllamaEmbeddings

    from app.core.config import settings

    embedder = OllamaEmbeddings(model=settings.EMBEDDING_MODEL)
    labels = SUB_CATEGORIES
    vectors = np.array(embedder.embed_documents([_LABEL_DESCRIPTIONS[l] for l in labels]), dtype="float32")
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    return labels, vectors, embedder


def embedding_match(text: str) -> tuple[str, float]:
    """Stage 2. Cosine-nearest canonical label, with its similarity."""
    import numpy as np

    labels, matrix, embedder = _label_matrix()
    query = np.array(embedder.embed_query(text), dtype="float32")
    norm = np.linalg.norm(query)
    if norm == 0:
        return UNMAPPED, 0.0
    sims = matrix @ (query / norm)
    best = int(sims.argmax())
    return labels[best], float(sims[best])


def normalize(text: str | None, *, use_embeddings: bool = True) -> dict:
    """Map a free-text classification onto the taxonomy.

    Returns the resolved sub- and primary-category, which stage resolved it,
    and the similarity when stage 2 was used. Keeping the stage in the record
    lets the paper report how much of the accuracy rests on the alias table
    versus the embedding fallback — a reviewer will ask.
    """
    text = (text or "").strip()
    if not text:
        return {"sub": UNMAPPED, "primary": UNMAPPED, "stage": "empty", "similarity": 0.0}

    if _ABSTENTIONS.match(text):
        return {"sub": UNMAPPED, "primary": UNMAPPED, "stage": "abstained", "similarity": 0.0}

    hit = alias_match(text)
    if hit:
        return {"sub": hit, "primary": SUB_TO_PRIMARY[hit], "stage": "alias", "similarity": 1.0}

    if not use_embeddings:
        return {"sub": UNMAPPED, "primary": UNMAPPED, "stage": "no-alias", "similarity": 0.0}

    label, similarity = embedding_match(text)
    if label is UNMAPPED or similarity < MIN_SIMILARITY:
        return {"sub": UNMAPPED, "primary": UNMAPPED, "stage": "below-threshold", "similarity": similarity}

    return {"sub": label, "primary": SUB_TO_PRIMARY[label], "stage": "embedding", "similarity": similarity}
