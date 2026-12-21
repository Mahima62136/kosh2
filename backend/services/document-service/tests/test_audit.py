import json

import pytest
from sqlalchemy import select

from app.models import DocumentOutbox
from tests.conftest import auth
from tests.test_documents import PDF, ananya, ravi, upload  # noqa: F401  (fixtures)


@pytest.fixture
def admin(keys):
    return auth(keys, "user-admin", "admin")


def audit_events(app) -> list[dict]:
    with app.state.session_factory() as session:
        rows = session.scalars(
            select(DocumentOutbox).where(DocumentOutbox.topic.like("audit.%")).order_by(DocumentOutbox.id)
        ).all()
        return [row.body["payload"] for row in rows]


def test_upload_is_audited_with_owner_and_outcome(client, app, ananya):
    doc_id = upload(client, ananya).json()["id"]
    [event] = audit_events(app)
    assert event == {
        "actor_id": "user-ananya", "actor_role": "advisor", "action": "create",
        "resource_type": "document", "resource_id": doc_id, "owner_id": "user-ananya", "outcome": "allowed",
    }


def test_refused_reference_upload_is_audited_as_denied(client, app, ananya):
    response = upload(client, ananya, scope="reference")
    assert response.status_code == 403
    [event] = audit_events(app)
    assert event["action"] == "create" and event["outcome"] == "denied"


def test_read_is_audited(client, app, ananya):
    doc_id = upload(client, ananya).json()["id"]
    assert client.get(f"/api/v1/documents/{doc_id}", headers=ananya).status_code == 200
    assert audit_events(app)[-1]["action"] == "read"
    assert audit_events(app)[-1]["outcome"] == "allowed"


def test_another_advisors_read_is_denied_and_audited(client, app, ananya, ravi):
    doc_id = upload(client, ananya).json()["id"]
    assert client.get(f"/api/v1/documents/{doc_id}", headers=ravi).status_code == 404
    last = audit_events(app)[-1]
    assert last["actor_id"] == "user-ravi" and last["outcome"] == "denied" and last["owner_id"] == "user-ananya"


def test_list_is_audited_without_listing_contents(client, app, ananya):
    upload(client, ananya)
    client.get("/api/v1/documents", headers=ananya)
    last = audit_events(app)[-1]
    assert last["action"] == "read" and last["resource_id"] == "list:user"


def test_delete_is_audited_and_refused_delete_is_denied(client, app, ananya, ravi):
    doc_id = upload(client, ananya).json()["id"]
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=ravi).status_code == 404
    assert audit_events(app)[-1]["outcome"] == "denied"
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=ananya).status_code == 204
    last = audit_events(app)[-1]
    assert last["action"] == "delete" and last["outcome"] == "allowed"


def test_unknown_id_is_not_audited(client, app, ananya):
    before = len(audit_events(app))
    assert client.get("/api/v1/documents/00000000-0000-0000-0000-000000000001", headers=ananya).status_code == 404
    assert len(audit_events(app)) == before


def test_audit_payloads_never_carry_the_file_name(client, app, ananya):
    upload(client, ananya, name="my-private-statement.pdf")
    client.get("/api/v1/documents", headers=ananya)
    assert "my-private-statement" not in json.dumps(audit_events(app))
