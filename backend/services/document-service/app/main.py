"""document-service: stores uploaded files and their metadata. Publishes document.uploaded for ingestion.
Owns document_db. The file bytes live in object storage; this database holds only metadata."""

from kosh_common.app import create_app as create_base_app
from kosh_common.db import make_engine, make_session_factory

from app.api.documents import router as documents_router
from app.config import Settings
from app.db import Base
from app.storage import MinioStorage, Storage


def create_app(settings: Settings | None = None, database_url: str | None = None, storage: Storage | None = None):
    settings = settings or Settings()
    if not settings.jwt_public_key:
        raise RuntimeError("JWT_PUBLIC_KEY is required: document-service checks tokens itself")
    app = create_base_app(settings)

    engine = make_engine(database_url or settings.database_url)
    Base.metadata.create_all(engine)  # dev only; production uses migrations

    app.state.settings = settings
    app.state.session_factory = make_session_factory(engine)
    app.state.storage = storage or MinioStorage(settings)
    app.include_router(documents_router)
    return app
