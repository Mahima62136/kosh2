"""auth-service: accounts, tokens, roles and admin access grants. Owns auth_db."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from fastapi import FastAPI

from kosh_common.app import create_app as create_base_app
from kosh_common.bus import RabbitEventPublisher
from kosh_common.outbox import relay_forever
from kosh_common.rbac import Authorizer

from app.api.auth import router as auth_router
from app.api.grants import router as grants_router
from app.api.internal import router as internal_router
from app.api.keys import router as keys_router
from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.keys import key_id, load_keys
from app.models import AuthOutbox

POLICY_FILE = Path(__file__).with_name("policy.csv")


def create_app(settings: Settings | None = None, database_url: str | None = None) -> FastAPI:
    settings = settings or Settings()
    app = create_base_app(settings)

    engine = make_engine(database_url or settings.database_url)
    # Dev convenience. Production uses Alembic migrations (not added yet) and does not call create_all.
    Base.metadata.create_all(engine)
    session_factory = make_session_factory(engine)

    private_pem, public_pem = load_keys(settings, settings.jwt_private_key)
    public_key_obj = serialization.load_pem_public_key(public_pem.encode())

    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.private_key = private_pem
    app.state.public_key = public_pem
    app.state.public_key_obj = public_key_obj
    app.state.key_id = key_id(public_pem)
    app.state.authorizer = Authorizer(POLICY_FILE)

    for router in (auth_router, grants_router, internal_router, keys_router):
        app.include_router(router)

    app.router.lifespan_context = _lifespan(settings, session_factory)
    return app


def _lifespan(settings: Settings, session_factory):
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if not settings.rabbitmq_url:
            yield  # no broker configured: events stay in the outbox until one is
            return
        publisher = RabbitEventPublisher(settings.rabbitmq_url)
        await publisher.connect()
        task = asyncio.create_task(relay_forever(session_factory, AuthOutbox, publisher))
        try:
            yield
        finally:
            task.cancel()
            await publisher.close()

    return lifespan
