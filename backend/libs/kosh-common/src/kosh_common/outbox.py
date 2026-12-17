"""Transactional outbox. A service writes its event in the same transaction as the change, so an event
is never lost if the broker is down. relay_once publishes pending rows. Delivery is at-least-once:
if the process dies after publishing but before marking a row, the event is sent again, and consumers
ignore duplicates by event_id."""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import JSON, DateTime, Integer, String, Uuid, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from kosh_common.events import EventEnvelope

log = logging.getLogger(__name__)


class OutboxMixin:
    """Add to a service's declarative base: class AuthOutbox(OutboxMixin, Base): __tablename__ = "outbox" """

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[UUID] = mapped_column(Uuid, unique=True)
    topic: Mapped[str] = mapped_column(String(100))
    body: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)


class Publisher(Protocol):
    async def publish(self, topic: str, body: dict[str, Any]) -> None: ...


def enqueue(session: Session, outbox_model: type, envelope: EventEnvelope) -> None:
    """Call inside the caller's transaction. The commit that saves the change also saves the event."""
    session.add(
        outbox_model(
            event_id=envelope.event_id,
            topic=envelope.event_type,
            body=envelope.model_dump(mode="json"),
        )
    )


async def relay_once(session_factory: Callable[[], Session], outbox_model: type, publisher: Publisher, batch: int = 100) -> int:
    with session_factory() as session:
        rows = session.scalars(
            select(outbox_model).where(outbox_model.published_at.is_(None)).order_by(outbox_model.id).limit(batch)
        ).all()
        for row in rows:
            await publisher.publish(row.topic, row.body)
            row.published_at = datetime.now(UTC)
        session.commit()
        return len(rows)


async def relay_forever(session_factory: Callable[[], Session], outbox_model: type, publisher: Publisher, interval: float = 1.0) -> None:
    """Background loop for the service's lifetime. A broker outage is logged and retried, never raised."""
    while True:
        try:
            sent = await relay_once(session_factory, outbox_model, publisher)
        except Exception:
            log.exception("outbox relay failed; retrying")
            sent = 0
        await asyncio.sleep(0 if sent else interval)
