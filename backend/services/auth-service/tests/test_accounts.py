from tests.conftest import PASSWORD, add_user, auth, login, outbox_rows


def test_advisor_can_register_and_login(client):
    response = client.post("/api/v1/auth/register", json={"email": "ravi@example.com", "password": PASSWORD})
    assert response.status_code == 201
    assert response.json()["role"] == "advisor"
    tokens = login(client, "ravi@example.com")
    assert tokens["token_type"] == "bearer" and tokens["access_token"] and tokens["refresh_token"]


def test_duplicate_email_is_rejected(client):
    body = {"email": "ravi@example.com", "password": PASSWORD}
    client.post("/api/v1/auth/register", json=body)
    assert client.post("/api/v1/auth/register", json=body).status_code == 409


def test_short_password_is_rejected(client):
    assert client.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "short"}).status_code == 422


def test_wrong_password_and_unknown_email_look_the_same(client, app):
    add_user(app, "ravi@example.com", "advisor")
    wrong = client.post("/api/v1/auth/login", json={"email": "ravi@example.com", "password": "wrong password here"})
    unknown = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong password here"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_register_always_creates_an_advisor(client):
    response = client.post("/api/v1/auth/register", json={"email": "boss@example.com", "password": PASSWORD})
    assert response.json()["role"] == "advisor"


def test_me_requires_a_valid_token(client, app):
    add_user(app, "ravi@example.com", "advisor")
    assert client.get("/api/v1/auth/me").status_code == 401
    token = login(client, "ravi@example.com")["access_token"]
    assert client.get("/api/v1/auth/me", headers=auth(token)).json()["role"] == "advisor"
    assert client.get("/api/v1/auth/me", headers=auth(token + "x")).status_code == 401


def test_refresh_rotates_and_reuse_revokes_all_sessions(client, app):
    add_user(app, "ravi@example.com", "advisor")
    first = login(client, "ravi@example.com")
    second = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert second.status_code == 200
    # Presenting the old token again means it was copied. Every session of that user is revoked.
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert reused.status_code == 401
    newest = client.post("/api/v1/auth/refresh", json={"refresh_token": second.json()["refresh_token"]})
    assert newest.status_code == 401


def test_logout_revokes_refresh_token(client, app):
    add_user(app, "ravi@example.com", "advisor")
    tokens = login(client, "ravi@example.com")
    assert client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]}).status_code == 204
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_login_writes_audit_events_without_email(client, app):
    add_user(app, "ravi@example.com", "advisor")
    client.post("/api/v1/auth/login", json={"email": "ravi@example.com", "password": "wrong password here"})
    login(client, "ravi@example.com")
    rows = outbox_rows(app)
    assert [r.topic for r in rows] == ["audit.access", "audit.access"]
    assert all("ravi@example.com" not in str(r.body) for r in rows)
    assert {r.body["payload"]["outcome"] for r in rows} == {"denied", "allowed"}


def test_jwks_publishes_the_signing_key(client, app):
    keys = client.get("/.well-known/jwks.json").json()["keys"]
    assert keys[0]["kty"] == "RSA" and keys[0]["alg"] == "RS256" and keys[0]["kid"] == app.state.key_id
    assert "d" not in keys[0]  # private part never leaves the service


def test_advisor_owns_their_account_events_and_admin_events_have_no_owner(client, app):
    advisor_id = add_user(app, "ravi@example.com", "advisor")
    add_user(app, "admin@example.com", "admin")
    client.post("/api/v1/auth/login", json={"email": "ravi@example.com", "password": "wrong password here"})
    login(client, "ravi@example.com")
    login(client, "admin@example.com")
    by_owner = {r.body["payload"]["actor_role"]: r.body["payload"].get("owner_id") for r in outbox_rows(app)}
    assert by_owner["advisor"] == str(advisor_id)
    assert by_owner["admin"] is None


def test_unknown_email_login_has_no_owner(client, app):
    client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong password here"})
    assert outbox_rows(app)[-1].body["payload"].get("owner_id") is None
