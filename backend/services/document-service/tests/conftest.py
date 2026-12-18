from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ISSUER, AUDIENCE = "kosh-auth", "kosh"


class MemoryStorage:
    """Keeps objects in a dict. Stands in for MinIO in tests; MinioStorage is not exercised here."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.fail_put = False

    def put(self, key, data, content_type):
        if self.fail_put:
            raise OSError("storage down")
        self.objects[key] = (data, content_type)

    def get(self, key):
        return self.objects[key][0]

    def delete(self, key):
        self.objects.pop(key, None)


@pytest.fixture(scope="session")
def keys():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    public_pem = private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return private_pem, public_pem


@pytest.fixture
def storage():
    return MemoryStorage()


@pytest.fixture
def app(tmp_path, keys, storage):
    settings = Settings(
        service_name="document-service", app_env="test", jwt_public_key=keys[1], max_upload_bytes=1024,
    )
    return create_app(settings, database_url=f"sqlite:///{tmp_path / 'documents.db'}", storage=storage)


@pytest.fixture
def client(app):
    return TestClient(app)


def auth(keys, user_id: str, role: str) -> dict:
    now = datetime.now(UTC)
    claims = {"sub": user_id, "role": role, "iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + timedelta(minutes=5)}
    return {"Authorization": f"Bearer {jwt.encode(claims, keys[0], algorithm='RS256')}"}
