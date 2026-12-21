"""Reads document.parsed from RabbitMQ and applies it to profile records.

Same policy as ingestion-worker: bad input is rejected at once and dead-lettered; a database or broker failure is
not acknowledged, so it is retried. The queue is a quorum queue whose delivery limit is one attempt plus RETRIES
retries, after which the broker dead-letters the message. Logs carry ids and counts only."""

import asyncio
import logging
from collections.abc import Callable

from faststream import AckPolicy
from faststream.exceptions import RejectMessage
from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitMessage, RabbitQueue
from sqlalchemy.orm import Session

from kosh_common.bus import EVENTS_EXCHANGE

from app.ingest import apply_document_parsed

log = logging.getLogger(__name__)
QUEUE_NAME = "profile-service.document-parsed"
RETRIES = 3
DEAD_LETTER_EXCHANGE = "kosh.dead-letter"
DEAD_LETTER_QUEUE = "profile-service.dead-letter"
DEAD_LETTER_KEY = "profile.failed"


def _queue_arguments() -> dict:
    return {
        "x-queue-type": "quorum",
        "x-delivery-limit": RETRIES + 1,
        "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
        "x-dead-letter-routing-key": DEAD_LETTER_KEY,
    }


async def declare_dead_letter(broker: RabbitBroker) -> None:
    exchange = await broker.declare_exchange(RabbitExchange(DEAD_LETTER_EXCHANGE, type=ExchangeType.DIRECT, durable=True))
    queue = await broker.declare_queue(RabbitQueue(DEAD_LETTER_QUEUE, durable=True, arguments={"x-queue-type": "quorum"}))
    await queue.bind(exchange, routing_key=DEAD_LETTER_KEY)


def _apply(session_factory: Callable[[], Session], body: dict) -> bool:
    with session_factory() as session:
        return apply_document_parsed(session, body)


def build_consumer(url: str, session_factory: Callable[[], Session]) -> RabbitBroker:
    broker = RabbitBroker(url)
    events = RabbitExchange(EVENTS_EXCHANGE, type=ExchangeType.TOPIC, durable=True)
    queue = RabbitQueue(QUEUE_NAME, durable=True, routing_key="document.parsed", arguments=_queue_arguments())

    @broker.subscriber(queue, exchange=events, ack_policy=AckPolicy.NACK_ON_ERROR)
    async def on_document_parsed(body: dict, message: RabbitMessage) -> None:
        try:
            applied = await asyncio.to_thread(_apply, session_factory, body)
        except ValueError as exc:
            log.warning("rejected document.parsed (%s); dead-lettered", type(exc).__name__)
            raise RejectMessage() from exc
        except Exception:
            log.warning("document.parsed failed on attempt %s; will retry", message.headers.get("x-delivery-count", 1))
            raise
        log.info("document.parsed %s", "applied" if applied else "already applied, skipped")

    return broker
