"""audit-service: append-only record of who read or changed what. Owns audit_db."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from kosh_common.app import create_app as create_base_app
from kosh_common.db import make_engine, make_session_factory

from app.api.events import router as events_router
from app.config import Settings
from app.consumer import build_broker
from app.db import Base
from app.models import install_database_guard


def create_app(settings: Settings | None = None, database_url: str | None = None) -> FastAPI:
    settings = settings or Settings()
    if not settings.jwt_public_key:
        raise RuntimeError("JWT_PUBLIC_KEY is required: audit-service checks tokens itself")
    app = create_base_app(settings)

    engine = make_engine(database_url or settings.database_url)
    Base.metadata.create_all(engine)  # dev only; production uses migrations
    install_database_guard(engine)
    session_factory = make_session_factory(engine)

    app.state.settings = settings
    app.state.session_factory = session_factory
    app.include_router(events_router)

    if settings.rabbitmq_url:
        broker = build_broker(settings.rabbitmq_url, session_factory)

        @asynccontextmanager
        async def lifespan(_: FastAPI) -> AsyncIterator[None]:
            await broker.start()
            try:
                yield
            finally:
                await broker.stop()

        app.router.lifespan_context = lifespan
    return app
