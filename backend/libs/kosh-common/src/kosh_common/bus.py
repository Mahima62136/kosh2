"""RabbitMQ publisher for outbox events. Events go to one topic exchange; the routing key is the event type."""

from typing import Any

from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange

EVENTS_EXCHANGE = "kosh.events"


class RabbitEventPublisher:
    def __init__(self, url: str) -> None:
        self._broker = RabbitBroker(url)
        self._exchange = RabbitExchange(EVENTS_EXCHANGE, type=ExchangeType.TOPIC, durable=True)

    async def connect(self) -> None:
        await self._broker.connect()

    async def close(self) -> None:
        await self._broker.stop()

    async def publish(self, topic: str, body: dict[str, Any]) -> None:
        await self._broker.publish(body, exchange=self._exchange, routing_key=topic, persist=True)
