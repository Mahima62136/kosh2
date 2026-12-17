"""Stores one audit event. Idempotent: a repeated event_id is stored once and reported as a duplicate."""

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kosh_common.events import AUDIT_EVENT_TYPES, AuditPayload, EventEnvelope

from app.models import AuditEvent


class InvalidAuditEvent(ValueError):
    """The message is not a valid audit event. It is rejected, not retried."""


def store(session: Session, raw: dict) -> bool:
    """Returns True if stored, False if this event_id was already stored."""
    try:
        envelope = EventEnvelope.model_validate(raw)
        if envelope.event_type not in AUDIT_EVENT_TYPES:
            raise InvalidAuditEvent(f"not an audit event: {envelope.event_type}")
        payload = AuditPayload.model_validate(envelope.payload)
    except ValidationError as exc:
        raise InvalidAuditEvent("payload failed validation") from exc

    if session.scalar(select(AuditEvent.id).where(AuditEvent.event_id == envelope.event_id)) is not None:
        return False
    session.add(AuditEvent.from_envelope(envelope, payload))
    try:
        session.commit()
    except IntegrityError:
        # Another consumer stored the same event between the check and the insert.
        session.rollback()
        return False
    return True
