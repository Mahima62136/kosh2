import time

from sqlalchemy import select

from app.models import ProfileOutbox
from tests.conftest import FakePublisher, auth
from tests.test_profile import holding


def wait_for(predicate, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def test_each_change_publishes_profile_updated(client, app, keys):
    headers = auth(keys, "7", "advisor")
    client.post("/api/v1/profile/holdings", json=holding(), headers=headers)
    client.post("/api/v1/profile/income", json={"financial_year": "2026-27", "kind": "salary", "amount": "100"}, headers=headers)
    with app.state.session_factory() as session:
        topics = [r.topic for r in session.scalars(select(ProfileOutbox).order_by(ProfileOutbox.id))]
    assert topics == ["profile.updated", "profile.updated"]


def test_event_matches_the_contract(client, app, keys):
    client.post("/api/v1/profile/loans", json={"lender": "HDFC", "principal": "500000", "annual_rate": "8.5", "tenure_months": 240},
                headers=auth(keys, "7", "advisor"))
    with app.state.session_factory() as session:
        body = session.scalars(select(ProfileOutbox)).one().body
    assert body["event_type"] == "profile.updated"
    assert body["payload"] == {"owner_id": "7", "changed": ["loans"], "source_document_id": None}
    assert set(body["payload"]) == {"owner_id", "changed", "source_document_id"}


def test_relay_publishes_to_the_broker(tmp_path, keys):
    from app.config import Settings
    from app.main import create_app
    from fastapi.testclient import TestClient

    broker = FakePublisher()
    app = create_app(Settings(service_name="profile-service", app_env="test", jwt_public_key=keys[1]),
                     database_url=f"sqlite:///{tmp_path / 'relay.db'}", publisher=broker)
    with TestClient(app) as client:
        client.post("/api/v1/profile/holdings", json=holding(), headers=auth(keys, "7", "advisor"))
        assert wait_for(lambda: broker.sent)
    assert broker.sent[0][0] == "profile.updated"


def test_event_waits_in_outbox_while_broker_is_down(tmp_path, keys):
    from app.config import Settings
    from app.main import create_app
    from fastapi.testclient import TestClient

    broker = FakePublisher(fail=True)
    app = create_app(Settings(service_name="profile-service", app_env="test", jwt_public_key=keys[1]),
                     database_url=f"sqlite:///{tmp_path / 'down.db'}", publisher=broker)
    with TestClient(app) as client:
        assert client.post("/api/v1/profile/holdings", json=holding(), headers=auth(keys, "7", "advisor")).status_code == 201
        time.sleep(1.5)
        with app.state.session_factory() as session:
            pending = session.scalars(select(ProfileOutbox).where(ProfileOutbox.published_at.is_(None))).all()
            assert len(pending) == 1
    assert broker.sent == []
