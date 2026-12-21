"""Handles one document.uploaded event: check it, fetch the file, check its hash, extract text, chunk it, and read
statement records. Chunks are not stored yet; embedding and search belong to retrieval-service."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import NAMESPACE_OID, UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from kosh_common.events import EventEnvelope

from app.chunk import chunk_text
from app.errors import IntegrityError
from app.extract import extract_text
from app.parse import Records, parse_statement

UPLOADED = "document.uploaded"
PARSED = "document.parsed"
PRODUCER = "ingestion-worker"


class DocumentUploaded(BaseModel):
    """Mirrors contracts/events/document.uploaded.v1.json. Unknown fields are refused."""

    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    owner_id: str = Field(min_length=1, max_length=64)
    scope: Literal["user", "reference"]
    storage_key: str = Field(min_length=1, max_length=512)
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=100)
    size_bytes: int = Field(ge=1)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


@dataclass
class Processed:
    document: DocumentUploaded
    chunks: list[str]
    records: Records | None


def process_document(envelope_raw: dict, fetch: Callable[[str], bytes], chunk_chars: int, overlap: int) -> Processed:
    envelope = EventEnvelope.model_validate(envelope_raw)
    if envelope.event_type != UPLOADED:
        raise ValueError(f"not a {UPLOADED} event: {envelope.event_type}")
    doc = DocumentUploaded.model_validate(envelope.payload)
    data = fetch(doc.storage_key)
    if len(data) != doc.size_bytes or hashlib.sha256(data).hexdigest() != doc.sha256:
        raise IntegrityError("stored file does not match the uploaded checksum")
    text = extract_text(doc.content_type, data)
    return Processed(
        document=doc,
        chunks=chunk_text(text, size=chunk_chars, overlap=overlap),
        records=parse_statement(text),
    )


def parsed_event(processed: Processed) -> EventEnvelope | None:
    """The document.parsed event for a recognised statement, or None. The event id is derived from the document
    and its checksum, so a redelivered message produces the same id and consumers can drop the duplicate."""
    if processed.records is None:
        return None
    doc = processed.document
    payload = {"document_id": str(doc.document_id), "owner_id": doc.owner_id, **processed.records.to_payload()}
    return EventEnvelope(
        event_id=uuid5(NAMESPACE_OID, f"{PARSED}:{doc.document_id}:{doc.sha256}"),
        event_type=PARSED,
        schema_version=1,
        occurred_at=datetime.now(UTC),
        producer=PRODUCER,
        payload=payload,
    )
