"""The outbox relay must publish document.uploaded and must not lose it when the broker is down."""

import asyncio
import time
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import create_app
from app.models import DocumentOutbox

from tests.conftest import auth

PDF = b"%PDF-1.4 statement for April"


class FakePublisher:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[str, dict]] = []
        self.fail = fail

    async def connect(self) -> None:
        pass

    async def close(self) -> None:
        pass

    async def publish(self, topic: str, body: dict) -> None:
        if self.fail:
            raise ConnectionError("broker down")
        self.sent.append((topic, body))


def upload(client, headers):
    return client.post("/api/v1/documents", headers=headers, files={"file": ("statement.pdf", PDF, "application/octet-stream")},
                       data={"scope": "user"})


def wait_for(predicate, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def test_upload_is_published_to_the_broker(tmp_path, keys, storage):
    publisher = FakePublisher()
    app = create_app(_settings(keys), database_url=f"sqlite:///{tmp_path / 'relay.db'}", storage=storage, publisher=publisher)
    with TestClient(app) as client:
        response = upload(client, auth(keys, "7", "advisor"))
        assert response.status_code == 201
        assert wait_for(lambda: publisher.sent), "relay did not publish the event"
    topic, body = publisher.sent[0]
    assert topic == "document.uploaded"
    assert body["payload"]["document_id"] == response.json()["id"]
    assert body["payload"]["owner_id"] == "7"
    assert "PDF" not in str(body)  # the event carries metadata only, never the file bytes


def test_event_waits_in_outbox_while_broker_is_down(tmp_path, keys, storage):
    broker = FakePublisher(fail=True)
    app = create_app(_settings(keys), database_url=f"sqlite:///{tmp_path / 'down.db'}", storage=storage, publisher=broker)
    with TestClient(app) as client:
        assert upload(client, auth(keys, "7", "advisor")).status_code == 201
        time.sleep(1.5)  # relay has tried and failed at least once
        with app.state.session_factory() as session:
            pending = session.scalars(select(DocumentOutbox).where(DocumentOutbox.published_at.is_(None), DocumentOutbox.topic == "document.uploaded")).all()
            assert len(pending) == 1
    assert broker.sent == []


def _settings(keys):
    from app.config import Settings

    return Settings(service_name="document-service", app_env="test", jwt_public_key=keys[1], max_upload_bytes=1024)
