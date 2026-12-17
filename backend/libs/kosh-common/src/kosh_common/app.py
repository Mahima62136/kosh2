"""App factory every service uses: logging, health, metrics, tracing and a request id header."""

import uuid

from fastapi import FastAPI, Request
from prometheus_fastapi_instrumentator import Instrumentator

from kosh_common import __version__
from kosh_common.logging_setup import configure_logging
from kosh_common.settings import KoshSettings
from kosh_common.tracing import configure_tracing


def create_app(settings: KoshSettings) -> FastAPI:
    configure_logging(settings.service_name, settings.log_level)
    app = FastAPI(title=settings.service_name, version=__version__)

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": settings.service_name}

    Instrumentator().instrument(app).expose(app, include_in_schema=False)
    configure_tracing(settings, app)
    return app
