"""Audit events. Stored once per event_id and never changed or deleted."""

from datetime import datetime

from uuid import UUID

from sqlalchemy import DateTime, String, Uuid, event
from sqlalchemy.orm import Mapped, Session, mapped_column

from kosh_common.db import utcnow
from kosh_common.events import AuditPayload, EventEnvelope

from app.db import Base


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    event_id: Mapped[UUID] = mapped_column(Uuid, unique=True)
    event_type: Mapped[str] = mapped_column(String(40))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    producer: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str] = mapped_column(String(64), index=True)
    actor_role: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(20))
    resource_type: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[str] = mapped_column(String(64))
    owner_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    outcome: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    agent: Mapped[str | None] = mapped_column(String(64), nullable=True)

    @classmethod
    def from_envelope(cls, envelope: EventEnvelope, payload: AuditPayload) -> "AuditEvent":
        return cls(
            event_id=envelope.event_id,
            event_type=envelope.event_type,
            occurred_at=envelope.occurred_at,
            producer=envelope.producer,
            actor_id=payload.actor_id,
            actor_role=payload.actor_role,
            action=payload.action,
            resource_type=payload.resource_type,
            resource_id=payload.resource_id,
            owner_id=payload.owner_id,
            outcome=payload.outcome,
            reason=payload.reason,
            agent=payload.agent,
        )


@event.listens_for(Session, "before_flush")
def _refuse_changes_to_audit_rows(session: Session, flush_context, instances) -> None:
    """Application-level guard: an audit row cannot be changed or deleted through the ORM."""
    for obj in list(session.dirty) + list(session.deleted):
        if isinstance(obj, AuditEvent):
            raise PermissionError("audit events are append-only")


APPEND_ONLY_SQL = """
CREATE OR REPLACE FUNCTION audit_refuse_change() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'audit events are append-only';
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS audit_events_append_only ON audit_events;
CREATE TRIGGER audit_events_append_only BEFORE UPDATE OR DELETE ON audit_events
  FOR EACH ROW EXECUTE FUNCTION audit_refuse_change();
"""


def install_database_guard(engine) -> None:
    """Database-level guard (Postgres). The table owner could still drop the trigger, so production
    also gives the service a separate role with INSERT and SELECT only (set up with the migrations)."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        conn.exec_driver_sql(APPEND_ONLY_SQL)
