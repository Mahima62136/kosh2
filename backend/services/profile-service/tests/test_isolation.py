from tests.conftest import auth
from tests.test_profile import holding


def test_one_advisor_cannot_see_or_delete_another_advisors_rows(client, keys):
    client.post("/api/v1/profile/holdings", json=holding(), headers=auth(keys, "7", "advisor"))
    other = auth(keys, "8", "advisor")
    assert client.get("/api/v1/profile/holdings", headers=other).json() == []
    assert client.delete("/api/v1/profile/holdings/1", headers=other).status_code == 404
    assert len(client.get("/api/v1/profile/holdings", headers=auth(keys, "7", "advisor")).json()) == 1


def test_admin_is_refused_profile_data_until_a_grant_exists(client, keys):
    admin = auth(keys, "1", "admin")
    assert client.get("/api/v1/profile/holdings", headers=admin).status_code == 403
    assert client.post("/api/v1/profile/holdings", json=holding(), headers=admin).status_code == 403


def test_no_token_is_refused(client):
    assert client.get("/api/v1/profile/holdings").status_code == 401
    assert client.get("/api/v1/profile/holdings", headers={"Authorization": "Bearer junk"}).status_code == 401
