"""Server entry point: uvicorn app.asgi:app. Tests import app.main instead, so nothing connects at import time."""

from app.main import create_app

app = create_app()
