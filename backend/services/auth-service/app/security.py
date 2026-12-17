"""Password hashing (Argon2 via pwdlib), refresh tokens, and RS256 access tokens."""

import hashlib
import secrets
import uuid
from datetime import timedelta

import jwt
from pwdlib import PasswordHash

from kosh_common.auth import Role
from app.db import utcnow

_hasher = PasswordHash.recommended()
# Checked when the email is unknown, so a login attempt takes the same time either way.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    return _hasher.verify(password, password_hash or _DUMMY_HASH)


def new_refresh_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_access_token(user_id: int, role: Role, private_key: str, issuer: str, audience: str, ttl_minutes: int) -> str:
    now = utcnow()
    claims = {
        "sub": str(user_id),
        "role": role.value,
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + timedelta(minutes=ttl_minutes),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(claims, private_key, algorithm="RS256")
