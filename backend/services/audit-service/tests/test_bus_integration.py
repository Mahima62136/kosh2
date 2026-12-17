"""End to end through RabbitMQ: publish an event the way the outbox relay does, and check audit stores it.
Runs only when RABBITMQ_URL is set (for example amqp://guest:guest@localhost:5672/)."""

import asyncio
import os

import pytest
from sqlalchemy import func, select

from kosh_common.bus import RabbitEventPublisher
from kosh_common.db import make_engine, make_session_factory

from app.consumer import build_broker
from app.db import Base
from app.models import AuditEvent
from tests.conftest import event_dict

RABBIT = os.environ.get("RABBITMQ_URL")


@pytest.mark.skipif(not RABBIT, reason="set RABBITMQ_URL to run the broker test")
def test_event_published_to_rabbitmq_is_stored_once(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'bus.db'}")
    Base.metadata.create_all(engine)
    session_factory = make_session_factory(engine)

    def stored_count() -> int:
        with session_factory() as session:
            return session.scalar(select(func.count()).select_from(AuditEvent))

    async def run() -> int:
        broker = build_broker(RABBIT, session_factory)
        await broker.start()
        publisher = RabbitEventPublisher(RABBIT)
        await publisher.connect()
        try:
            raw = event_dict()
            await publisher.publish("audit.access", raw)
            await publisher.publish("audit.access", raw)  # redelivery of the same event
            for _ in range(100):
                await asyncio.sleep(0.1)
                if stored_count() >= 1:
                    await asyncio.sleep(0.5)
                    break
            return stored_count()
        finally:
            await publisher.close()
            await broker.stop()

    assert asyncio.run(run()) == 1
