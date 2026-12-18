"""Reads document.uploaded from RabbitMQ. Logs counts only: document text is personal data and never goes to logs."""

import logging
from collections.abc import Callable

from faststream.exceptions import RejectMessage
from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue

from kosh_common.bus import EVENTS_EXCHANGE

from app.extract import ExtractionFailed, UnsupportedContentType
from app.pipeline import IntegrityError, process_document

log = logging.getLogger(__name__)
QUEUE_NAME = "ingestion-worker.document-uploaded"


def build_broker(url: str, fetch: Callable[[str], bytes], chunk_chars: int, overlap: int) -> RabbitBroker:
    broker = RabbitBroker(url)
    exchange = RabbitExchange(EVENTS_EXCHANGE, type=ExchangeType.TOPIC, durable=True)
    queue = RabbitQueue(QUEUE_NAME, durable=True, routing_key="document.uploaded")

    @broker.subscriber(queue, exchange=exchange)
    def on_document_uploaded(body: dict) -> None:
        try:
            chunks = process_document(body, fetch, chunk_chars, overlap)
        except (IntegrityError, UnsupportedContentType, ExtractionFailed, ValueError) as exc:
            # Bad input will not fix itself on retry. Reject without requeue.
            log.warning("rejected document.uploaded: %s", type(exc).__name__)
            raise RejectMessage() from exc
        log.info("processed document.uploaded: %d chunks", len(chunks))

    return broker
