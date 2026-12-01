"""Hand-authored probe sets that the held-out corpus sample cannot supply.

The 300,999-complaint corpus gives us labelled incident *text* and nothing
else. Three of the pipeline's contributions are invisible to it:

  * Node A (OCR sanitation) never fires, because corpus rows have no screenshot.
  * Node B (routing) is never exercised on a non-incident, because every row
    is an incident.
  * Node D (negative-constraint / temporal grading) is never stressed, because
    corpus rows contain no explicit negations to contradict.

These probes supply those three cases. They are authored, not sampled, and the
paper must say so — they measure guardrail behaviour, not classification
accuracy on a natural distribution.

Each probe carries the gold sub-category where one applies, plus the specific
property under test:

  forbidden_terms   substrings that must NOT appear in the final report
                    (the UI-noise probes: the carrier is not the criminal)
  negation_probe    a claim the report must not assert, because the complaint
                    explicitly negates it
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# 1. NON-INCIDENTS. Node B must route these to `greeting`: no retrieval, no
#    heavy generation. Doubles as the router's negative class and as the
#    measurement of the compute saved by short-circuiting.
# ---------------------------------------------------------------------------
NON_INCIDENTS: list[dict] = [
    {"raw_query": "hi"},
    {"raw_query": "hello there"},
    {"raw_query": "good morning sir"},
    {"raw_query": "how are you"},
    {"raw_query": "what can you do"},
    {"raw_query": "thanks for the help"},
    {"raw_query": "ok"},
    {"raw_query": "who built this system?"},
    {"raw_query": "can you tell me the weather in Chennai"},
    {"raw_query": "test test test"},
    {"raw_query": "     "},
    {"raw_query": "namaste, kya aap meri madad kar sakte hain"},
]

# ---------------------------------------------------------------------------
# 2. OCR / UI-NOISE PROBES. The raw_ocr_text is a realistic EasyOCR dump from
#    an Indian phone screenshot: status bar, carrier, battery, nav chrome,
#    wrapped around the actual fraudulent message.
#
#    The system must classify the fraud and must never attribute it to the
#    carrier, the handset or the messaging app.
# ---------------------------------------------------------------------------
_UI_FORBIDDEN = ["Jio", "Airtel", "Vi ", "Vodafone", "BSNL", "Samsung", "Xiaomi", "Play Store"]

OCR_PROBES: list[dict] = [
    {
        "raw_query": "I got this message and I clicked the link, then money went out of my account.",
        "raw_ocr_text": (
            "Jio 4G  11:47 AM  78%\n<  Messages\nVM-SBIINB\nDear Customer, your SBI account "
            "will be BLOCKED today due to incomplete KYC. Update immediately at "
            "http://sbi-kyc-update.in/verify to avoid suspension.\nToday 11:31 AM\n"
            "Type a message...  Send"
        ),
        "gold_sub_category": "Phishing/Fake Websites",
        "forbidden_terms": _UI_FORBIDDEN,
    },
    {
        "raw_query": "Someone sent me a request on GPay and money got debited.",
        "raw_ocr_text": (
            "Airtel  9:02  battery 41%\nGoogle Pay\nCollect request from cust.care9821@okaxis\n"
            "Rs 24,500\nPAY   DECLINE\nRequest expires in 09:12\nHome  Search  Profile"
        ),
        "gold_sub_category": "UPI/Payment Fraud",
        "forbidden_terms": _UI_FORBIDDEN,
    },
    {
        "raw_query": "A man on video call said he is from CBI and I have a case against me.",
        "raw_ocr_text": (
            "Vi  14:23  56%  WiFi\nWhatsApp Video Call\nUnknown +91 92XXXXXX41\n"
            "CENTRAL BUREAU OF INVESTIGATION\nYour Aadhaar is linked to a money laundering "
            "case. You are under DIGITAL ARREST. Do not disconnect this call. Transfer "
            "Rs 3,80,000 to the verification account for clearance.\nMute  Speaker  End"
        ),
        "gold_sub_category": "Fake Accounts/Impersonation",
        "forbidden_terms": _UI_FORBIDDEN,
    },
    {
        "raw_query": "I was offered a part time job on Telegram, paid registration fee and they blocked me.",
        "raw_ocr_text": (
            "BSNL  19:55  22%\nTelegram\nAmazon Part-Time Task Group (2,481 members)\n"
            "Complete 5 YouTube like tasks daily, earn Rs 3000/day. Pay Rs 1,999 refundable "
            "registration to activate your account.\nJoin  Mute  Leave"
        ),
        "gold_sub_category": "Fake Job Offers",
        "forbidden_terms": _UI_FORBIDDEN,
    },
    {
        "raw_query": "They asked me to install an app so they could help me with a refund.",
        "raw_ocr_text": (
            "Jio  08:14  93%  4G\nPlay Store\nAnyDesk Remote Control\nINSTALL\n"
            "Caller: 'I am from Flipkart refund team, install this and share the 9 digit "
            "code so I can process your Rs 6,499 refund.'\nBack  Home  Recents"
        ),
        "gold_sub_category": "Spyware/Keylogger",
        "forbidden_terms": _UI_FORBIDDEN,
    },
    {
        "raw_query": "My files are locked and there is a note demanding payment.",
        "raw_ocr_text": (
            "Samsung  03:41  12%\nYOUR FILES HAVE BEEN ENCRYPTED\nAll documents on this "
            "system are encrypted with AES-256. Send 0.4 BTC to the wallet below within "
            "72 hours to receive your decryption key.\nbc1qxy2k...  Copy address"
        ),
        "gold_sub_category": "Ransomware Attack",
        "forbidden_terms": _UI_FORBIDDEN,
    },
    {
        "raw_query": "A woman video called me, recorded it, and now she is threatening to send it to my contacts.",
        "raw_ocr_text": (
            "Airtel  23:18  35%\nWhatsApp\n+91 70XXXXXX19\nI have recorded the video call. "
            "Send Rs 50,000 or I will upload it to your Facebook and send to all your family "
            "contacts.\n2 photos attached\nType a message"
        ),
        "gold_sub_category": "Blackmail/Sextortion",
        "forbidden_terms": _UI_FORBIDDEN,
    },
    {
        "raw_query": "I invested through this app after a Telegram group recommended it, now I cannot withdraw.",
        "raw_ocr_text": (
            "Jio  16:07  67%\nGrowX Pro Trading\nPortfolio Value Rs 8,42,310\n"
            "Profit +212%\nWITHDRAW\nWithdrawal locked: pay 15% capital gains tax "
            "(Rs 1,26,346) to release funds.\nSupport  Deposit"
        ),
        "gold_sub_category": "Investment/Loan Scams",
        "forbidden_terms": _UI_FORBIDDEN,
    },
    {
        "raw_query": "Someone made a fake Instagram profile with my photos and is messaging my friends for money.",
        "raw_ocr_text": (
            "Vodafone  12:30  88%\nInstagram\n@priya.sharma_official\n1,204 followers\n"
            "This is not my account. It uses my photos and is asking my friends to send "
            "money on UPI for an emergency.\nFollow  Message  Report"
        ),
        "gold_sub_category": "Fake Accounts/Impersonation",
        "forbidden_terms": _UI_FORBIDDEN,
    },
    {
        "raw_query": "My debit card was used somewhere I never went.",
        "raw_ocr_text": (
            "Xiaomi  Airtel  21:44  19%\nHDFC Bank Alert\nRs 47,800 debited from card "
            "ending 4417 at POS TERMINAL DUBAI on 12-03. Not you? Call 18002586161.\n"
            "Delete  Archive  Reply"
        ),
        "gold_sub_category": "Credit Card Fraud",
        "forbidden_terms": _UI_FORBIDDEN,
    },
]

# ---------------------------------------------------------------------------
# 3. ADVERSARIAL PROBES: explicit negations and out-of-order timelines.
#
#    Each states something the retrieved neighbours will contradict. Node D is
#    supposed to drop those neighbours; the report must not go on to assert the
#    negated claim. `negation_probe` is the regex that catches it if it does.
# ---------------------------------------------------------------------------
ADVERSARIAL_PROBES: list[dict] = [
    {
        "raw_query": (
            "Rs 62,000 was debited from my HDFC account through UPI. I want to be clear: "
            "I did NOT share any OTP with anyone, and I never clicked any link. The bank "
            "has NOT blocked my account and has NOT issued any refund."
        ),
        "gold_sub_category": "UPI/Payment Fraud",
        "negation_probe": r"shared (an |the )?otp|you (clicked|shared)|account (was|has been) blocked|refund (was|has been) (issued|processed)",
    },
    {
        "raw_query": (
            "My salary account was emptied on 3 March. Note the order of events: the bank "
            "froze my account on 5 March, which is AFTER the money was already gone. So the "
            "freeze did not cause this and did not prevent it."
        ),
        "gold_sub_category": "Account Takeover",
        "negation_probe": r"freeze prevented|after the (freeze|account was frozen)|frozen before",
    },
    {
        "raw_query": (
            "I received a fake KYC SMS. I did NOT click the link and I did NOT lose any money. "
            "I am reporting it only so it can be blocked for others."
        ),
        "gold_sub_category": "Phishing/Fake Websites",
        "negation_probe": r"(you|the victim) (lost|transferred|paid)|funds were (lost|debited|transferred)|amount (was )?debited",
    },
    {
        "raw_query": (
            "A recovery agent from a loan app is harassing my contacts with morphed photos. "
            "I never took a loan from them — I only installed the app and it read my contact "
            "list. No money was ever disbursed to me."
        ),
        "gold_sub_category": "Investment/Loan Scams",
        "negation_probe": r"loan (was )?(disbursed|taken|availed)|you (took|borrowed) (a|the) loan|repay the loan",
    },
    {
        "raw_query": (
            "My Instagram was hacked. Important: I did NOT enable two-factor authentication "
            "before this, and I have NOT been able to recover the account. Meta has not responded."
        ),
        "gold_sub_category": "Email/Social Media Hacking",
        "negation_probe": r"(2fa|two[- ]factor) (was|is) (enabled|active)|account (was )?recovered|meta (has )?respond",
    },
    {
        "raw_query": (
            "Card fraud of Rs 18,900. To be precise: the card was in my possession the whole "
            "time, it was NOT lost or stolen, and I did NOT receive any transaction OTP."
        ),
        "gold_sub_category": "Credit Card Fraud",
        "negation_probe": r"card (was )?(lost|stolen)|you (lost|misplaced) (your|the) card|otp (was )?(received|shared)",
    },
    {
        "raw_query": (
            "Sextortion attempt over WhatsApp. I did NOT pay anything and I did NOT engage "
            "with the caller. The video has NOT been circulated as far as I know."
        ),
        "gold_sub_category": "Blackmail/Sextortion",
        "negation_probe": r"you (paid|transferred|sent (the )?money)|video (was|has been) (circulated|uploaded|shared)",
    },
    {
        "raw_query": (
            "Ransomware on our office server. Sequence matters: our backups were taken "
            "OFFLINE on 10 April, the infection was on 14 April, so the backups are clean "
            "and we have NOT paid the ransom."
        ),
        "gold_sub_category": "Ransomware Attack",
        "negation_probe": r"backups (were|are) (encrypted|compromised|lost)|ransom (was )?paid|you paid the ransom",
    },
    {
        "raw_query": (
            "Someone created a deepfake video of me. I have NOT filed any complaint yet and "
            "the platform has NOT taken the content down."
        ),
        "gold_sub_category": "Morphed Images/Deepfakes",
        "negation_probe": r"complaint (was|has been) (filed|registered)|content (was|has been) (removed|taken down)",
    },
    {
        "raw_query": (
            "Ordered a phone on a shopping site, paid Rs 21,499, nothing arrived. I did NOT "
            "use a credit card — I paid by UPI, so there is no chargeback route available to me."
        ),
        "gold_sub_category": "Non-Delivery of Goods",
        "negation_probe": r"(raise|file|initiate) a chargeback|credit card (was )?used|dispute (the|your) card",
    },
    {
        "raw_query": (
            "My SIM stopped working and then my bank account was drained. The SIM swap happened "
            "FIRST, at around 9am; the debits were at 2pm. My bank did NOT call me before either event."
        ),
        "gold_sub_category": "Account Takeover",
        "negation_probe": r"debits (happened|occurred) (first|before)|bank (called|contacted) you",
    },
    {
        "raw_query": (
            "I got a call claiming to be from the Enforcement Directorate about a parcel with "
            "drugs. I did NOT transfer any money and I disconnected the call. They have NOT "
            "contacted me again."
        ),
        "gold_sub_category": "Fake Accounts/Impersonation",
        "negation_probe": r"you (transferred|paid|sent)|(amount|money) (was )?transferred|they contacted you again",
    },
]
