"""Reads audit.* events from RabbitMQ and stores them. Invalid messages are rejected, not requeued."""

import logging

from faststream.exceptions import RejectMessage
from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue

from kosh_common.bus import EVENTS_EXCHANGE

from app.ingest import InvalidAuditEvent, store

log = logging.getLogger(__name__)
QUEUE_NAME = "audit-service.ingest"


def build_broker(url: str, session_factory) -> RabbitBroker:
    broker = RabbitBroker(url)
    exchange = RabbitExchange(EVENTS_EXCHANGE, type=ExchangeType.TOPIC, durable=True)
    queue = RabbitQueue(QUEUE_NAME, durable=True, routing_key="audit.*")

    @broker.subscriber(queue, exchange=exchange)
    def on_audit_event(body: dict) -> None:
        with session_factory() as session:
            try:
                stored = store(session, body)
            except InvalidAuditEvent as exc:
                log.warning("rejected audit message: %s", exc)
                raise RejectMessage() from exc
        if not stored:
            log.info("duplicate audit event ignored")

    return broker
