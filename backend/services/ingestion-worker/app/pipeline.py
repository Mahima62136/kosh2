"""Handles one document.uploaded event: check it, fetch the file, check its hash, extract text, chunk it.
Returns chunks only. Nothing is stored yet; storage and embedding come in the next slice."""

import hashlib
from collections.abc import Callable
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from kosh_common.events import EventEnvelope

from app.chunk import chunk_text
from app.extract import extract_text

UPLOADED = "document.uploaded"


class IntegrityError(ValueError):
    """The stored bytes do not match the sha256 in the event. The file is not processed."""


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


def process_document(envelope_raw: dict, fetch: Callable[[str], bytes], chunk_chars: int, overlap: int) -> list[str]:
    envelope = EventEnvelope.model_validate(envelope_raw)
    if envelope.event_type != UPLOADED:
        raise ValueError(f"not a {UPLOADED} event: {envelope.event_type}")
    doc = DocumentUploaded.model_validate(envelope.payload)
    data = fetch(doc.storage_key)
    if len(data) != doc.size_bytes or hashlib.sha256(data).hexdigest() != doc.sha256:
        raise IntegrityError("stored file does not match the uploaded checksum")
    text = extract_text(doc.content_type, data)
    return chunk_text(text, size=chunk_chars, overlap=overlap)
