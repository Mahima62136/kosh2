"""Reads document.uploaded from RabbitMQ and publishes document.parsed for recognised statements.

Retry and dead-letter policy:
- A permanent error (bad input) is rejected at once and dead-lettered.
- A transient error is not acknowledged, so the broker redelivers it. The queue is a quorum queue with a delivery
  limit of RETRIES, so after RETRIES retries the message goes to the dead-letter exchange.
Logs carry ids and counts only. Document text and personal values never reach logs."""

import asyncio
import logging
from collections.abc import Callable

from faststream import AckPolicy
from faststream.exceptions import RejectMessage
from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitMessage, RabbitQueue

from kosh_common.bus import EVENTS_EXCHANGE

from app.errors import PermanentError, UnsupportedContentType
from app.pipeline import PARSED, process_document, parsed_event

log = logging.getLogger(__name__)
QUEUE_NAME = "ingestion-worker.document-uploaded"
RETRIES = 3
DEAD_LETTER_EXCHANGE = "kosh.dead-letter"
DEAD_LETTER_QUEUE = "ingestion-worker.dead-letter"
DEAD_LETTER_KEY = "ingestion.failed"


def _queue_arguments() -> dict:
    return {
        "x-queue-type": "quorum",
        "x-delivery-limit": RETRIES + 1,  # the original attempt plus RETRIES retries
        "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
        "x-dead-letter-routing-key": DEAD_LETTER_KEY,
    }


async def declare_dead_letter(broker: RabbitBroker) -> None:
    """Creates the dead-letter exchange and a durable queue that holds failed messages for review."""
    exchange = await broker.declare_exchange(RabbitExchange(DEAD_LETTER_EXCHANGE, type=ExchangeType.DIRECT, durable=True))
    queue = await broker.declare_queue(RabbitQueue(DEAD_LETTER_QUEUE, durable=True, arguments={"x-queue-type": "quorum"}))
    await queue.bind(exchange, routing_key=DEAD_LETTER_KEY)


def build_broker(url: str, fetch: Callable[[str], bytes], chunk_chars: int, overlap: int) -> RabbitBroker:
    broker = RabbitBroker(url)
    events = RabbitExchange(EVENTS_EXCHANGE, type=ExchangeType.TOPIC, durable=True)
    queue = RabbitQueue(QUEUE_NAME, durable=True, routing_key="document.uploaded", arguments=_queue_arguments())

    @broker.subscriber(queue, exchange=events, ack_policy=AckPolicy.NACK_ON_ERROR)
    async def on_document_uploaded(body: dict, message: RabbitMessage) -> None:
        try:
            # Parsing and chunking are CPU-bound, so they run off the event loop.
            processed = await asyncio.to_thread(process_document, body, fetch, chunk_chars, overlap)
        except UnsupportedContentType:
            # Not a failure: no reader exists yet for this type (Word, Excel, images come in a later slice).
            log.info("skipped document.uploaded: file type has no reader yet")
            return
        except (PermanentError, ValueError) as exc:
            log.warning("rejected document.uploaded (%s); dead-lettered", type(exc).__name__)
            raise RejectMessage() from exc
        except Exception as exc:
            attempt = message.headers.get("x-delivery-count", 1)  # 1-based: 1 is the first attempt
            log.warning("document.uploaded failed (%s) on attempt %d; will retry", type(exc).__name__, attempt)
            raise

        log.info("processed document.uploaded: %d chunks", len(processed.chunks))
        event = parsed_event(processed)
        if event is not None:
            await broker.publish(event.model_dump(mode="json"), exchange=events, routing_key=PARSED)
            log.info("published document.parsed: %s", event.event_id)

    return broker
