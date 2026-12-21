"""document-service: stores uploaded files and their metadata. Publishes document.uploaded for ingestion.
Owns document_db. The file bytes live in object storage; this database holds only metadata."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from kosh_common.app import create_app as create_base_app
from kosh_common.bus import RabbitEventPublisher
from kosh_common.db import make_engine, make_session_factory
from kosh_common.outbox import Publisher, relay_forever

from app.api.documents import router as documents_router
from app.config import Settings
from app.db import Base
from app.models import DocumentOutbox
from app.storage import MinioStorage, Storage


def create_app(settings: Settings | None = None, database_url: str | None = None, storage: Storage | None = None,
               publisher: Publisher | None = None) -> FastAPI:
    """publisher is injected by tests. In normal runs the broker is taken from settings.rabbitmq_url."""
    settings = settings or Settings()
    if not settings.jwt_public_key:
        raise RuntimeError("JWT_PUBLIC_KEY is required: document-service checks tokens itself")
    app = create_base_app(settings)

    engine = make_engine(database_url or settings.database_url)
    Base.metadata.create_all(engine)  # dev only; production uses migrations
    session_factory = make_session_factory(engine)

    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.storage = storage or MinioStorage(settings)
    app.include_router(documents_router)
    app.router.lifespan_context = _lifespan(settings, session_factory, publisher)
    return app


def _lifespan(settings: Settings, session_factory, injected: Publisher | None):
    """Runs the outbox relay for the life of the process, so document.uploaded reaches the broker."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if injected is None and not settings.rabbitmq_url:
            yield  # no broker configured: events wait in the outbox until one is
            return
        owned = injected is None
        publisher = injected or RabbitEventPublisher(settings.rabbitmq_url)
        if owned:
            await publisher.connect()
        task = asyncio.create_task(relay_forever(session_factory, DocumentOutbox, publisher))
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            if owned:
                await publisher.close()

    return lifespan
