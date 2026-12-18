import hashlib
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.pipeline import IntegrityError, process_document

DATA = b"Salary credited 1,20,000. SIP of 5,000 monthly into a mutual fund."


def envelope(payload: dict, event_type: str = "document.uploaded") -> dict:
    return {
        "event_id": str(uuid4()), "event_type": event_type, "schema_version": 1,
        "occurred_at": datetime.now(UTC).isoformat(), "producer": "document-service", "payload": payload,
    }


def payload(**overrides) -> dict:
    base = {
        "document_id": str(uuid4()), "owner_id": "7", "scope": "user", "storage_key": "users/7/statement.txt",
        "filename": "statement.txt", "content_type": "text/plain", "size_bytes": len(DATA),
        "sha256": hashlib.sha256(DATA).hexdigest(),
    }
    base.update(overrides)
    return base


def fetch_from(data: bytes):
    return lambda key: data


def test_valid_upload_is_chunked():
    chunks = process_document(envelope(payload()), fetch_from(DATA), chunk_chars=1000, overlap=100)
    assert chunks == [DATA.decode()]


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
