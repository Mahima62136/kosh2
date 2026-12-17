"""Entry point. Routers from app/api are added here; health, metrics and tracing come from kosh-common."""

from kosh_common.app import create_app

from app.config import Settings

settings = Settings()
app = create_app(settings)
