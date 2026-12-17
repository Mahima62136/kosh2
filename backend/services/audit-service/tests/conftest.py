from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from kosh_common.events import AuditPayload, audit_envelope

from app.config import Settings
from app.main import create_app

ISSUER, AUDIENCE = "kosh-auth", "kosh"


@pytest.fixture(scope="session")
def keys():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    public_pem = private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return private_pem, public_pem


@pytest.fixture
def app(tmp_path, keys):
    settings = Settings(service_name="audit-service", app_env="test", database_url=f"sqlite:///{tmp_path / 'audit.db'}", jwt_public_key=keys[1])
    return create_app(settings)


@pytest.fixture
def client(app):
    return TestClient(app)


def token(keys, user_id: str, role: str) -> dict:
    now = datetime.now(UTC)
    claims = {"sub": user_id, "role": role, "iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + timedelta(minutes=5)}
    return {"Authorization": f"Bearer {jwt.encode(claims, keys[0], algorithm='RS256')}"}


def event_dict(*, actor_id="7", owner_id="7", action="read", event_type="audit.access", actor_role="advisor") -> dict:
    payload = AuditPayload(actor_id=actor_id, actor_role=actor_role, action=action, resource_type="profile",
                           resource_id="profile-1", owner_id=owner_id, outcome="allowed")
    return audit_envelope("profile-service", event_type, uuid4(), datetime.now(UTC), payload).model_dump(mode="json")
