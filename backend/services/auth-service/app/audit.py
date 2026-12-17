"""Writes audit events to the outbox in the same transaction as the change they describe."""

import uuid
from datetime import datetime

from kosh_common.events import AuditPayload, EventEnvelope, audit_envelope
from kosh_common.outbox import enqueue

from app.db import utcnow
from app.models import AuthOutbox

PRODUCER = "auth-service"
ADMIN_ACTIONS = {"grant", "revoke"}


def record(session, *, actor_id: int, actor_role: str, action: str, resource_type: str, resource_id: int | str,
           outcome: str, owner_id: int | None = None, reason: str | None = None) -> EventEnvelope:
    event_type = "audit.admin_action" if action in ADMIN_ACTIONS else "audit.access"
    payload = AuditPayload(
        actor_id=str(actor_id),
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        owner_id=str(owner_id) if owner_id is not None else None,
        outcome=outcome,
        reason=reason,
    )
    envelope = audit_envelope(PRODUCER, event_type, uuid.uuid4(), utcnow(), payload)
    enqueue(session, AuthOutbox, envelope)
    return envelope
