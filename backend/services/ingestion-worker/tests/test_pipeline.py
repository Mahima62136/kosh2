import hashlib
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.errors import IntegrityError
from app.pipeline import parsed_event, process_document

DATA = b"Salary credited 1,20,000. SIP of 5,000 monthly into a mutual fund."

CSV = (
    "date,description,debit,credit,balance\n"
    "2026-01-01,SALARY CREDIT ACME TEST PVT LTD,,120000.00,125000.00\n"
    "2026-01-05,SIP DEBIT SAMPLE INDEX FUND,5000.00,,120000.00\n"
).encode()


def envelope(payload: dict, event_type: str = "document.uploaded") -> dict:
    return {
        "event_id": str(uuid4()), "event_type": event_type, "schema_version": 1,
        "occurred_at": datetime.now(UTC).isoformat(), "producer": "document-service", "payload": payload,
    }


def payload(data: bytes = DATA, content_type: str = "text/plain", **overrides) -> dict:
    base = {
        "document_id": str(uuid4()), "owner_id": "7", "scope": "user", "storage_key": "users/7/statement.txt",
        "filename": "statement.txt", "content_type": content_type, "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    base.update(overrides)
    return base


def fetch_from(data: bytes):
    return lambda key: data


def test_valid_upload_is_chunked():
    processed = process_document(envelope(payload()), fetch_from(DATA), chunk_chars=1000, overlap=100)
    assert processed.chunks == [DATA.decode()]


def test_unrecognised_layout_gives_no_records_and_no_event():
    processed = process_document(envelope(payload()), fetch_from(DATA), 1000, 100)
    assert processed.records is None
    assert parsed_event(processed) is None


def test_tampered_file_is_refused():
    tampered = DATA.replace(b"1,20,000", b"9,99,999")
    with pytest.raises(IntegrityError):
        process_document(envelope(payload()), fetch_from(tampered), 1000, 100)


def test_wrong_event_type_is_refused():
    with pytest.raises(ValueError):
        process_document(envelope(payload(), event_type="document.deleted"), fetch_from(DATA), 1000, 100)


def test_extra_fields_are_refused():
    with pytest.raises(ValueError):
        process_document(envelope(payload(pan_number="ABCDE1234F")), fetch_from(DATA), 1000, 100)


def test_bad_checksum_format_is_refused():
    with pytest.raises(ValueError):
        process_document(envelope(payload(sha256="not-a-hash")), fetch_from(DATA), 1000, 100)


def test_unknown_scope_is_refused():
    with pytest.raises(ValueError):
        process_document(envelope(payload(scope="public")), fetch_from(DATA), 1000, 100)


def test_bank_csv_produces_a_document_parsed_event():
    body = payload(CSV, content_type="text/plain")
    processed = process_document(envelope(body), fetch_from(CSV), 1000, 100)
    event = parsed_event(processed)
    assert event is not None
    assert event.event_type == "document.parsed"
    assert event.producer == "ingestion-worker"
    assert event.payload["owner_id"] == "7"
    assert event.payload["document_id"] == body["document_id"]
    assert event.payload["income"] == [{"financial_year": "2025-26", "kind": "salary", "amount": "120000.00"}]


def test_event_id_is_the_same_when_the_same_upload_is_redelivered():
    body = payload(CSV, content_type="text/plain")
    first = parsed_event(process_document(envelope(body), fetch_from(CSV), 1000, 100))
    second = parsed_event(process_document(envelope(body), fetch_from(CSV), 1000, 100))
    assert first.event_id == second.event_id
