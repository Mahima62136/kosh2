from kosh_common.logging_setup import mask_text


def test_pan_is_masked():
    assert mask_text("PAN ABCDE1234F on file") == "PAN <PAN> on file"


def test_email_and_phone_are_masked():
    text = mask_text("contact ravi@example.com or +91 98765 43210")
    assert "ravi@example.com" not in text
    assert "98765" not in text
    assert "<EMAIL>" in text and "<PHONE>" in text


def test_aadhaar_is_masked():
    assert mask_text("aadhaar 1234 5678 9012") == "aadhaar <AADHAAR>"


def test_amounts_and_dates_are_kept():
    text = "EMI 45000.50 on 2026-12-16 for 240 months"
    assert mask_text(text) == text
