import pytest
from sqlalchemy import select

from app.models import DocumentOutbox

from tests.conftest import auth

PDF = b"%PDF-1.4 statement for April"


def upload(client, headers, name="statement.pdf", data=PDF, scope="user"):
    return client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": (name, data, "application/octet-stream")},
        data={"scope": scope},
    )


@pytest.fixture
def ananya(keys):
    return auth(keys, "user-ananya", "advisor")


@pytest.fixture
def ravi(keys):
    return auth(keys, "user-ravi", "advisor")


@pytest.fixture
def admin(keys):
    return auth(keys, "admin-1", "admin")


def test_upload_stores_the_file_and_its_metadata(client, ananya, storage):
    response = upload(client, ananya)
    assert response.status_code == 201
    body = response.json()
    assert body["owner_id"] == "user-ananya"
    assert body["scope"] == "user"
    assert body["content_type"] == "application/pdf"
    assert body["size_bytes"] == len(PDF)
    assert len(body["sha256"]) == 64
    key = next(iter(storage.objects))
    assert key == f"user-ananya/{body['id']}.pdf"  # the object is named by id, not by the filename
    assert storage.objects[key][0] == PDF


def test_upload_writes_a_document_uploaded_event_in_the_same_save(client, app, ananya):
    body = upload(client, ananya).json()
    with app.state.session_factory() as session:
        row = session.scalars(select(DocumentOutbox).where(DocumentOutbox.topic == "document.uploaded")).one()
    assert row.topic == "document.uploaded"
    payload = row.body["payload"]
    assert payload["document_id"] == body["id"]
    assert payload["owner_id"] == "user-ananya"
    assert payload["storage_key"] == f"user-ananya/{body['id']}.pdf"
    assert set(payload) == {"document_id", "owner_id", "scope", "storage_key", "filename", "content_type", "size_bytes", "sha256"}
    assert row.body["producer"] == "document-service"


def test_the_same_file_twice_is_a_conflict(client, ananya):
    first = upload(client, ananya).json()
    again = upload(client, ananya, name="copy.pdf")
    assert again.status_code == 409
    assert first["id"] in again.json()["detail"]


def test_a_file_name_is_cleaned_of_path_parts(client, ananya, storage):
    body = upload(client, ananya, name="../../etc/passwd.pdf").json()
    assert body["filename"] == "passwd.pdf"
    assert all(".." not in key for key in storage.objects)


@pytest.mark.parametrize(
    "name, data, status",
    [
        ("notes.exe", b"MZ", 415),
        ("old.doc", b"x", 415),
        ("empty.pdf", b"", 400),
        ("big.pdf", b"%PDF" + b"0" * 2000, 413),
    ],
)
def test_refused_files(client, ananya, name, data, status):
    assert upload(client, ananya, name=name, data=data).status_code == status


def test_storage_failure_saves_nothing(client, ananya, storage, app):
    storage.fail_put = True
    assert upload(client, ananya).status_code == 503
    with app.state.session_factory() as session:
        assert session.scalars(select(DocumentOutbox)).all() == []


def test_upload_needs_a_token(client):
    assert client.post("/api/v1/documents", files={"file": ("a.pdf", PDF)}).status_code == 401


def test_only_admins_add_reference_documents(client, ananya, admin):
    assert upload(client, ananya, scope="reference").status_code == 403
    body = upload(client, admin, scope="reference").json()
    assert body["scope"] == "reference"


def test_personal_documents_are_private_to_their_owner(client, ananya, ravi):
    doc_id = upload(client, ananya).json()["id"]
    assert client.get(f"/api/v1/documents/{doc_id}", headers=ravi).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_id}", headers=ananya).status_code == 200
    assert [d["id"] for d in client.get("/api/v1/documents", headers=ravi).json()] == []
    assert [d["id"] for d in client.get("/api/v1/documents", headers=ananya).json()] == [doc_id]


def test_reference_documents_are_readable_by_everyone(client, admin, ananya):
    doc_id = upload(client, admin, scope="reference").json()["id"]
    assert client.get(f"/api/v1/documents/{doc_id}", headers=ananya).status_code == 200
    listed = client.get("/api/v1/documents?scope=reference", headers=ananya).json()
    assert [d["id"] for d in listed] == [doc_id]


def test_unknown_and_foreign_ids_look_the_same(client, ananya, ravi):
    doc_id = upload(client, ananya).json()["id"]
    missing = "00000000-0000-0000-0000-000000000000"
    a = client.get(f"/api/v1/documents/{doc_id}", headers=ravi)
    b = client.get(f"/api/v1/documents/{missing}", headers=ravi)
    assert a.status_code == b.status_code == 404
    assert a.json() == b.json()


def test_delete_removes_the_row_and_the_object(client, ananya, ravi, storage):
    doc_id = upload(client, ananya).json()["id"]
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=ravi).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=ananya).status_code == 204
    assert storage.objects == {}
    assert client.get(f"/api/v1/documents/{doc_id}", headers=ananya).status_code == 404


def test_only_admins_delete_reference_documents(client, admin, ananya):
    doc_id = upload(client, admin, scope="reference").json()["id"]
    assert client.get(f"/api/v1/documents/{doc_id}", headers=ananya).status_code == 200  # readable by all
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=ananya).status_code == 403
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=admin).status_code == 204


def test_health_is_ok(client):
    assert client.get("/health").json()["service"] == "document-service"
