"""What is masked, what is left alone, and the HTTP contract."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.detect import detect, mask, partial
from app.main import app as service

AADHAAR = "2345 6789 0124"  # passes the Verhoeff check
BAD_AADHAAR = "2345 6789 0125"  # same digits, wrong check digit
CARD = "4111 1111 1111 1111"  # passes the Luhn check


def types(text):
    return [(e.type, text[e.start : e.end]) for e in detect(text)]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("PAN: ABCPE1234F", [("PAN", "ABCPE1234F")]),
        ("my pan is abcpe1234f", [("PAN", "abcpe1234f")]),
        (f"Aadhaar {AADHAAR}", [("AADHAAR", AADHAAR)]),
        ("Aadhaar 234567890124", [("AADHAAR", "234567890124")]),
        ("Call +91 98765 43210 today", [("PHONE", "+91 98765 43210")]),
        ("Mobile: 9876543210.", [("PHONE", "9876543210")]),
        ("Write to ananya.rao@example.com", [("EMAIL", "ananya.rao@example.com")]),
        ("Pay to ananya@okaxis now", [("UPI", "ananya@okaxis")]),
        (f"Card {CARD}", [("CARD", CARD)]),
        ("A/c No. 50100123456789 at HDFC", [("BANK_ACCOUNT", "50100123456789")]),
        ("Account number: 1234 5678 9012 34", [("BANK_ACCOUNT", "1234 5678 9012 34")]),
    ],
)
def test_identifiers_are_found(text, expected):
    assert types(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        f"Aadhaar {BAD_AADHAAR}",  # fails the checksum
        "Card 4111 1111 1111 1112",  # fails the Luhn check
        "ABCDE1234F",  # fourth letter D is not a holder type
        "Your SIP of ₹15,300 a month",
        "Loan ₹38,50,000 at 8.6% for 216 months",
        "Rs 9876543210 was credited",  # an amount, not a phone number
        "NAV 55.1234 on 24-Nov-2026",
        "Scheme code 120470, folio 1234567",  # a folio number is not masked without an account keyword
        "Order 98765432101234",  # 14 digits, no account keyword, no valid card
        "year 2047 and 2038",
    ],
)
def test_ordinary_text_is_left_alone(text):
    assert detect(text) == []


def test_same_value_gets_the_same_token_across_texts():
    masked = mask(["PAN ABCPE1234F", "again abcpe1234f and XYZPK9876L"], style="token")
    assert masked.texts == ["PAN [PAN_1]", "again [PAN_1] and [PAN_2]"]
    assert masked.counts == {"PAN": 3}


def test_partial_mask_keeps_the_last_four_and_is_stable_when_masked_again():
    text = f"PAN ABCPE1234F, Aadhaar {AADHAAR}, card {CARD}, mail ananya.rao@example.com, phone 9876543210"
    once = mask([text], style="partial").texts[0]
    assert once == (
        "PAN XXXXXX234F, Aadhaar XXXX XXXX 0124, card XXXX XXXX XXXX 1111, "
        "mail a***@example.com, phone XXXXXX3210"
    )
    assert detect(once) == []
    assert mask([once], style="partial").texts[0] == once


def test_spans_point_into_the_original_text():
    text = "Hi, PAN ABCPE1234F."
    [entities] = mask([text]).entities
    assert entities == [{"type": "PAN", "token": "[PAN_1]", "start": 8, "end": 18}]
    assert text[8:18] == "ABCPE1234F"


def test_partial_of_each_type():
    assert partial("PAN", "abcpe1234f") == "XXXXXX234F"
    assert partial("UPI", "ananya@okaxis") == "a***@okaxis"
    assert partial("BANK_ACCOUNT", "50100123456789") == "XXXXXXXXXX6789"


@pytest.fixture
def client():
    return TestClient(service)


def test_mask_endpoint(client):
    response = client.post("/internal/v1/mask", json={"texts": ["PAN ABCPE1234F", "nothing here"]})
    assert response.status_code == 200
    body = response.json()
    assert body["texts"] == ["PAN [PAN_1]", "nothing here"]
    assert body["entities"][1] == []
    assert body["counts"] == {"PAN": 1}
    assert "ABCPE1234F" not in response.text  # values are never echoed back


def test_partial_style_and_bad_style(client):
    body = client.post("/internal/v1/mask", json={"texts": ["9876543210"], "style": "partial"}).json()
    assert body["texts"] == ["XXXXXX3210"]
    assert client.post("/internal/v1/mask", json={"texts": ["x"], "style": "plain"}).status_code == 422


def test_detect_endpoint(client):
    assert client.post("/internal/v1/detect", json={"text": "plain words"}).json() == {"entities": [], "clean": True}
    body = client.post("/internal/v1/detect", json={"text": "mail a@b.co"}).json()
    assert body["clean"] is False and body["entities"][0]["type"] == "EMAIL"


def test_logs_hold_counts_not_values(client, caplog):
    with caplog.at_level(logging.DEBUG):
        client.post("/internal/v1/mask", json={"texts": [f"PAN ABCPE1234F Aadhaar {AADHAAR}"]})
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "ABCPE1234F" not in logged and AADHAAR not in logged
    assert "PAN" in logged


def test_oversized_request_is_refused(client):
    response = client.post("/internal/v1/mask", json={"texts": ["a" * 200_000] * 21})
    assert response.status_code == 413
