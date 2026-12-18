"""ingestion-worker: consumes document.uploaded and produces chunks. Has no request paths except /health."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from minio import Minio

from kosh_common.app import create_app as create_base_app

from app.config import Settings
from app.consumer import build_broker


def make_fetch(settings: Settings):
    client = Minio(settings.minio_endpoint, access_key=settings.minio_access_key,
                   secret_key=settings.minio_secret_key, secure=settings.minio_secure)

    def fetch(storage_key: str) -> bytes:
        response = client.get_object(settings.minio_bucket, storage_key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    return fetch


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = create_base_app(settings)
    app.state.settings = settings
    if settings.rabbitmq_url:
        broker = build_broker(settings.rabbitmq_url, make_fetch(settings), settings.chunk_chars, settings.chunk_overlap)

        @asynccontextmanager
        async def lifespan(_: FastAPI) -> AsyncIterator[None]:
            await broker.start()
            try:
                yield
            finally:
                await broker.stop()

        app.router.lifespan_context = lifespan
    return app
