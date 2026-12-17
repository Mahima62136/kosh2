from app.ingest import store
from tests.conftest import event_dict, token


def seed(app):
    with app.state.session_factory() as session:
        store(session, event_dict(actor_id="7", owner_id="7"))
        store(session, event_dict(actor_id="8", owner_id="8"))
        store(session, event_dict(actor_id="1", owner_id=None, actor_role="admin", action="read", event_type="audit.admin_action"))


def test_requires_a_token(client, app):
    assert client.get("/api/v1/audit/events").status_code == 401


def test_admin_sees_every_event(client, app, keys):
    seed(app)
    rows = client.get("/api/v1/audit/events", headers=token(keys, "1", "admin")).json()
    assert len(rows) == 3


def test_advisor_sees_only_events_about_their_own_data(client, app, keys):
    seed(app)
    rows = client.get("/api/v1/audit/events", headers=token(keys, "7", "advisor")).json()
    assert {r["owner_id"] for r in rows} == {"7"}


def test_advisor_cannot_ask_for_another_advisors_events(client, app, keys):
    seed(app)
    response = client.get("/api/v1/audit/events", params={"owner_id": "8"}, headers=token(keys, "7", "advisor"))
    assert response.status_code == 403


def test_service_token_is_not_a_user_role(client, app, keys):
    # Service tokens are not in the user-role model yet, so they are refused at the token check.
    assert client.get("/api/v1/audit/events", headers=token(keys, "9", "service")).status_code == 401


def test_limit_is_bounded(client, app, keys):
    assert client.get("/api/v1/audit/events", params={"limit": 500}, headers=token(keys, "1", "admin")).status_code == 422


def test_results_carry_ids_and_actions_only(client, app, keys):
    seed(app)
    row = client.get("/api/v1/audit/events", headers=token(keys, "1", "admin")).json()[0]
    assert set(row) == {"event_id", "event_type", "occurred_at", "producer", "actor_id", "actor_role", "action",
                        "resource_type", "resource_id", "owner_id", "outcome", "reason", "agent"}
