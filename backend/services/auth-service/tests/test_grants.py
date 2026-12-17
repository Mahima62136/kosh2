from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import AccessGrant, AuthOutbox
from tests.conftest import add_user, auth, login, outbox_rows


def setup_users(app, client):
    admin = add_user(app, "admin@example.com", "admin")
    ravi = add_user(app, "ravi@example.com", "advisor")
    asha = add_user(app, "asha@example.com", "advisor")
    return {
        "admin": auth(login(client, "admin@example.com")["access_token"]),
        "ravi": auth(login(client, "ravi@example.com")["access_token"]),
        "asha": auth(login(client, "asha@example.com")["access_token"]),
        "ravi_id": ravi, "asha_id": asha, "admin_id": admin,
    }


def request_grant(client, headers, owner_id, days=3):
    return client.post("/api/v1/grants", headers=headers, json={"owner_id": owner_id, "reason": "annual tax review", "days": days})


def test_admin_request_then_advisor_approve_then_check(client, app):
    u = setup_users(app, client)
    grant = request_grant(client, u["admin"], u["ravi_id"])
    assert grant.status_code == 201 and grant.json()["status"] == "requested"
    gid = grant.json()["id"]
    assert client.get("/internal/v1/grants/check", params={"admin_id": u["admin_id"], "owner_id": u["ravi_id"]}).json() == {"allowed": False}
    assert client.post(f"/api/v1/grants/{gid}/approve", headers=u["ravi"]).json()["status"] == "approved"
    assert client.get("/internal/v1/grants/check", params={"admin_id": u["admin_id"], "owner_id": u["ravi_id"]}).json() == {"allowed": True}


def test_grant_expires_after_its_days(client, app):
    u = setup_users(app, client)
    gid = request_grant(client, u["admin"], u["ravi_id"]).json()["id"]
    client.post(f"/api/v1/grants/{gid}/approve", headers=u["ravi"])
    with app.state.session_factory() as session:
        session.get(AccessGrant, gid).expires_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
    assert client.get("/internal/v1/grants/check", params={"admin_id": u["admin_id"], "owner_id": u["ravi_id"]}).json() == {"allowed": False}


def test_advisor_can_revoke_and_access_stops_at_once(client, app):
    u = setup_users(app, client)
    gid = request_grant(client, u["admin"], u["ravi_id"]).json()["id"]
    client.post(f"/api/v1/grants/{gid}/approve", headers=u["ravi"])
    assert client.post(f"/api/v1/grants/{gid}/revoke", headers=u["ravi"]).json()["status"] == "revoked"
    assert client.get("/internal/v1/grants/check", params={"admin_id": u["admin_id"], "owner_id": u["ravi_id"]}).json() == {"allowed": False}


def test_admin_cannot_approve_its_own_request(client, app):
    u = setup_users(app, client)
    gid = request_grant(client, u["admin"], u["ravi_id"]).json()["id"]
    assert client.post(f"/api/v1/grants/{gid}/approve", headers=u["admin"]).status_code == 403


def test_other_advisor_cannot_see_or_decide_a_grant(client, app):
    u = setup_users(app, client)
    gid = request_grant(client, u["admin"], u["ravi_id"]).json()["id"]
    assert client.post(f"/api/v1/grants/{gid}/approve", headers=u["asha"]).status_code == 404
    assert client.post(f"/api/v1/grants/{gid}/reject", headers=u["asha"]).status_code == 404
    assert client.get("/api/v1/grants/incoming", headers=u["asha"]).json() == []


def test_advisor_cannot_request_access_to_anyone(client, app):
    u = setup_users(app, client)
    assert request_grant(client, u["ravi"], u["asha_id"]).status_code == 403


def test_grant_without_approval_gives_no_access(client, app):
    u = setup_users(app, client)
    request_grant(client, u["admin"], u["ravi_id"])
    assert client.get("/internal/v1/grants/check", params={"admin_id": u["admin_id"], "owner_id": u["ravi_id"]}).json() == {"allowed": False}


def test_duration_limit_is_seven_days(client, app):
    u = setup_users(app, client)
    assert request_grant(client, u["admin"], u["ravi_id"], days=8).status_code == 422
    assert request_grant(client, u["admin"], u["ravi_id"], days=7).status_code == 201


def test_grant_must_target_an_advisor(client, app):
    u = setup_users(app, client)
    assert request_grant(client, u["admin"], u["admin_id"]).status_code == 404


def test_admin_sees_only_own_requests(client, app):
    u = setup_users(app, client)
    other = add_user(app, "other.admin@example.com", "admin")
    client.post("/api/v1/grants", headers=u["admin"], json={"owner_id": u["ravi_id"], "reason": "annual tax review", "days": 2})
    other_headers = auth(login(client, "other.admin@example.com")["access_token"])
    assert client.get("/api/v1/grants/outgoing", headers=other_headers).json() == []
    assert len(client.get("/api/v1/grants/outgoing", headers=u["admin"]).json()) == 1


def test_decisions_are_audited_without_the_free_text_reason(client, app):
    u = setup_users(app, client)
    gid = request_grant(client, u["admin"], u["ravi_id"]).json()["id"]
    client.post(f"/api/v1/grants/{gid}/approve", headers=u["ravi"])
    rows = outbox_rows(app)
    assert [r.topic for r in rows if r.body["payload"]["action"] == "grant"] == ["audit.admin_action", "audit.admin_action"]
    assert all("annual tax review" not in str(r.body) for r in rows)


def test_forward_auth_passes_identity_headers(client, app):
    setup_users(app, client)
    token = login(client, "ravi@example.com")["access_token"]
    ok = client.get("/internal/v1/forward-auth", headers=auth(token))
    assert ok.status_code == 200 and ok.headers["X-User-Role"] == "advisor"
    assert client.get("/internal/v1/forward-auth").status_code == 401
