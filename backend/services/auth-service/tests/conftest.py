from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.db import as_utc
from app.main import create_app
from app.models import AuthOutbox, User
from app.security import hash_password

PASSWORD = "correct horse battery"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    settings = Settings(service_name="auth-service", app_env="test", database_url=f"sqlite:///{tmp_path / 'auth.db'}")
    return create_app(settings)


@pytest.fixture
def client(app):
    return TestClient(app)


def add_user(app, email: str, role: str) -> int:
    with app.state.session_factory() as session:
        user = User(email=email, password_hash=hash_password(PASSWORD), role=role)
        session.add(user)
        session.commit()
        return user.id


def login(client, email: str) -> dict:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def outbox_rows(app) -> list[AuthOutbox]:
    with app.state.session_factory() as session:
        return list(session.scalars(select(AuthOutbox).order_by(AuthOutbox.id)))
