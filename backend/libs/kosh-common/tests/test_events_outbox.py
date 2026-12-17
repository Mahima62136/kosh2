import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from kosh_common.events import AuditPayload, EventEnvelope, audit_envelope
from kosh_common.outbox import OutboxMixin, enqueue, relay_once


class Base(DeclarativeBase):
    pass


class Outbox(OutboxMixin, Base):
    __tablename__ = "outbox"


class FakePublisher:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[str, dict]] = []
        self.fail = fail

    async def publish(self, topic, body):
        if self.fail:
            raise ConnectionError("broker down")
        self.sent.append((topic, body))


@pytest.fixture
def session_factory():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)


def make_audit(action="read"):
    payload = AuditPayload(actor_id="7", actor_role="advisor", action=action, resource_type="profile", resource_id="7", owner_id="7", outcome="allowed")
    return audit_envelope("auth-service", "audit.access", uuid4(), datetime.now(UTC), payload)


def test_audit_payload_rejects_unknown_fields():
    with pytest.raises(ValueError):
        AuditPayload(actor_id="1", actor_role="advisor", action="read", resource_type="x", resource_id="1", outcome="allowed", email="a@b.com")


def test_audit_payload_rejects_unknown_role():
    with pytest.raises(ValueError):
        AuditPayload(actor_id="1", actor_role="super_admin", action="read", resource_type="x", resource_id="1", outcome="allowed")


def test_envelope_rejects_non_audit_type_for_audit_helper():
    payload = AuditPayload(actor_id="1", actor_role="admin", action="read", resource_type="x", resource_id="1", outcome="allowed")
    with pytest.raises(ValueError):
        audit_envelope("svc", "document.uploaded", uuid4(), datetime.now(UTC), payload)


def test_enqueue_and_relay_publishes_and_marks(session_factory):
    envelope = make_audit()
    with session_factory() as session:
        enqueue(session, Outbox, envelope)
        session.commit()
    publisher = FakePublisher()
    sent = asyncio.run(relay_once(session_factory, Outbox, publisher))
    assert sent == 1
    assert publisher.sent[0][0] == "audit.access"
    assert publisher.sent[0][1]["event_id"] == str(envelope.event_id)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Outbox).where(Outbox.published_at.is_(None))) == 0


def test_failed_publish_keeps_row_pending(session_factory):
    with session_factory() as session:
        enqueue(session, Outbox, make_audit())
        session.commit()
    with pytest.raises(ConnectionError):
        asyncio.run(relay_once(session_factory, Outbox, FakePublisher(fail=True)))
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Outbox).where(Outbox.published_at.is_(None))) == 1


def test_duplicate_event_id_is_rejected(session_factory):
    envelope = make_audit()
    with session_factory() as session:
        enqueue(session, Outbox, envelope)
        session.commit()
    with session_factory() as session:
        enqueue(session, Outbox, envelope)
        with pytest.raises(Exception):
            session.commit()
