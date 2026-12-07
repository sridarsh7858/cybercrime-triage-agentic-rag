"""Regex identifier extraction. These complaints are hand-written test strings
(SYNTHETIC, not from the I4C dataset, which has all digits stripped)."""

from app.services.identifiers import extract_identifiers


def test_upi_complaint():
    ids = extract_identifiers(
        "On 12/03/2026 I got a call from 98765 43210. He sent a collect request from "
        "fraudster.kumar@ybl and Rs 25,000 was debited. UTR 412345678901. "
        "Please help, my email is victim.name@gmail.com")
    assert ids.phones == ["9876543210"]
    assert ids.upi_ids == ["fraudster.kumar@ybl"]
    assert ids.emails == ["victim.name@gmail.com"]
    assert ids.amounts_inr == [25000.0]
    assert ids.transaction_refs == ["412345678901"]
    assert ids.dates == ["12/03/2026"]


def test_email_is_not_upi():
    ids = extract_identifiers("mail sent from ceo.office@company.co.in asking for gift cards")
    assert ids.emails == ["ceo.office@company.co.in"]
    assert ids.upi_ids == []


def test_phone_prefixes():
    ids = extract_identifiers("called from +91 9123456789 and later 08765432109")
    assert ids.phones == ["9123456789", "8765432109"]


def test_indian_amount_formats():
    ids = extract_identifiers("lost 1,50,000/- first, then Rs.5000 and later 2 lakh rupees, total 3.5 lakh")
    assert ids.amounts_inr == [150000.0, 5000.0, 200000.0, 350000.0]


def test_card_never_stored_in_full():
    ids = extract_identifiers("my card 4111 1111 1111 1234 was used, another card ending with 9876")
    assert ids.card_last4 == ["1234", "9876"]
    assert ids.phones == []
    assert "4111111111111234" not in str(ids.model_dump())


def test_account_ifsc_and_url():
    ids = extract_identifiers("money went to account no 123456789012 IFSC sbin0001234 "
                              "via link https://sbi-kyc-update.example/login.")
    assert ids.bank_accounts == ["123456789012"]
    assert ids.transaction_refs == []  # the 12 digits are the account, not a UPI ref
    assert ids.ifsc == ["SBIN0001234"]
    assert ids.urls == ["https://sbi-kyc-update.example/login"]


def test_digit_free_dataset_text_gives_nothing():
    ids = extract_identifiers("fraud through upi googlepay please hold reverse the amount")
    assert ids.model_dump() == extract_identifiers("").model_dump()


def test_txn_id_is_not_a_card():
    ids = extract_identifiers("paid 2000 rs, txn id T2403121234567890 ref no 512312312312")
    assert ids.card_last4 == []
    assert ids.transaction_refs == ["T2403121234567890", "512312312312"]
    assert ids.amounts_inr == [2000.0]
