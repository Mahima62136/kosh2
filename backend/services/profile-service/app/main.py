"""profile-service: holdings, transactions, income and loans per advisor. Owns profile_db."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from kosh_common.app import create_app as create_base_app
from kosh_common.bus import RabbitEventPublisher
from kosh_common.db import make_engine, make_session_factory
from kosh_common.outbox import Publisher, relay_forever

from app.api.profile import router as profile_router
from app.config import Settings
from app.consumer import build_consumer, declare_dead_letter
from app.db import Base
from app.models import ProfileOutbox


def create_app(settings: Settings | None = None, database_url: str | None = None, publisher: Publisher | None = None) -> FastAPI:
    """publisher is injected by tests. In normal runs the broker comes from settings.rabbitmq_url."""
    settings = settings or Settings()
    if not settings.jwt_public_key:
        raise RuntimeError("JWT_PUBLIC_KEY is required: profile-service checks tokens itself")
    app = create_base_app(settings)

    engine = make_engine(database_url or settings.database_url)
    Base.metadata.create_all(engine)  # dev only; production uses migrations
    session_factory = make_session_factory(engine)

    app.state.settings = settings
    app.state.session_factory = session_factory
    app.include_router(profile_router)
    app.router.lifespan_context = _lifespan(settings, session_factory, publisher)
    return app


@asynccontextmanager
async def _consumer_running(settings: Settings, session_factory, injected) -> AsyncIterator[None]:
    """Reads document.parsed while the app runs. Tests inject a publisher and run without a broker."""
    if injected is not None or not settings.rabbitmq_url:
        yield
        return
    broker = build_consumer(settings.rabbitmq_url, session_factory)
    await broker.start()
    await declare_dead_letter(broker)
    try:
        yield
    finally:
        await broker.stop()


def _lifespan(settings: Settings, session_factory, injected: Publisher | None):
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with _consumer_running(settings, session_factory, injected):
            if injected is None and not settings.rabbitmq_url:
                yield  # no broker configured: events wait in the outbox until one is
                return
            owned = injected is None
            publisher = injected or RabbitEventPublisher(settings.rabbitmq_url)
            if owned:
                await publisher.connect()
            task = asyncio.create_task(relay_forever(session_factory, ProfileOutbox, publisher))
            try:
                yield
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
                if owned:
                    await publisher.close()

    return lifespan
