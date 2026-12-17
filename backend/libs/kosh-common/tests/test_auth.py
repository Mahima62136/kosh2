import time
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

from kosh_common.auth import Role, TokenError, verify_token

ISSUER = "kosh-auth"
AUDIENCE = "kosh"


@pytest.fixture(scope="module")
def keys():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private_pem, public_pem


def make_token(private_pem, **overrides):
    now = datetime.now(UTC)
    claims = {
        "sub": "42",
        "role": "advisor",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + timedelta(minutes=15),
    }
    claims.update(overrides)
    return jwt.encode(claims, private_pem, algorithm="RS256")


def test_valid_token_returns_principal(keys):
    private_pem, public_pem = keys
    principal = verify_token(make_token(private_pem), public_pem, ISSUER, AUDIENCE)
    assert principal.user_id == "42"
    assert principal.role is Role.ADVISOR


def test_expired_token_is_rejected(keys):
    private_pem, public_pem = keys
    token = make_token(private_pem, exp=datetime.now(UTC) - timedelta(seconds=5))
    with pytest.raises(TokenError):
        verify_token(token, public_pem, ISSUER, AUDIENCE)


def test_wrong_audience_is_rejected(keys):
    private_pem, public_pem = keys
    with pytest.raises(TokenError):
        verify_token(make_token(private_pem, aud="other"), public_pem, ISSUER, AUDIENCE)


def test_unknown_role_is_rejected(keys):
    private_pem, public_pem = keys
    with pytest.raises(TokenError, match="unknown role"):
        verify_token(make_token(private_pem, role="superuser"), public_pem, ISSUER, AUDIENCE)


def test_token_signed_with_other_key_is_rejected(keys):
    _, public_pem = keys
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    with pytest.raises(TokenError):
        verify_token(make_token(other_pem), public_pem, ISSUER, AUDIENCE)


def test_hs256_token_is_rejected(keys):
    _, public_pem = keys
    token = jwt.encode({"sub": "1", "role": "admin", "iss": ISSUER, "aud": AUDIENCE, "exp": time.time() + 60}, "x" * 32, algorithm="HS256")
    with pytest.raises(TokenError):
        verify_token(token, public_pem, ISSUER, AUDIENCE)
