"""Event envelope and payload models. They mirror contracts/events/*.json; keep the two in step."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AUDIT_EVENT_TYPES = ("audit.access", "audit.admin_action", "audit.agent_run")


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    event_type: str = Field(pattern=r"^[a-z]+(\.[a-z_]+)+$")
    schema_version: int = Field(ge=1)
    occurred_at: datetime
    producer: str = Field(min_length=1)
    trace_id: str | None = None
    payload: dict[str, Any]


class AuditPayload(BaseModel):
    """Audit facts only: ids, action names and outcomes. Never personal data."""

    model_config = ConfigDict(extra="forbid")

    actor_id: str = Field(min_length=1)
    actor_role: Literal["admin", "advisor", "service"]
    action: Literal["read", "create", "update", "delete", "grant", "revoke", "agent_run", "login", "logout"]
    resource_type: str = Field(min_length=1)
    resource_id: str = Field(min_length=1)
    owner_id: str | None = None
    outcome: Literal["allowed", "denied", "failed"]
    reason: str | None = Field(default=None, max_length=300)
    agent: str | None = None


def audit_envelope(producer: str, event_type: str, event_id: UUID, occurred_at: datetime, payload: AuditPayload) -> EventEnvelope:
    if event_type not in AUDIT_EVENT_TYPES:
        raise ValueError(f"not an audit event type: {event_type}")
    return EventEnvelope(
        event_id=event_id,
        event_type=event_type,
        schema_version=1,
        occurred_at=occurred_at,
        producer=producer,
        payload=payload.model_dump(exclude_none=True),
    )
