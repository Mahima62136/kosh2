from fastapi.testclient import TestClient

from kosh_common.app import create_app
from kosh_common.settings import KoshSettings


def test_health_and_request_id():
    app = create_app(KoshSettings(service_name="calc-service", app_env="test"))
    client = TestClient(app)
    response = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "calc-service"}
    assert response.headers["X-Request-ID"] == "abc-123"


def test_metrics_endpoint_is_exposed():
    app = create_app(KoshSettings(service_name="calc-service", app_env="test"))
    assert TestClient(app).get("/metrics").status_code == 200
