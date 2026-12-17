"""Verifies user tokens locally with auth-service's public key. No service calls auth-service per request."""

from dataclasses import dataclass
from enum import StrEnum

import jwt


class Role(StrEnum):
    ADMIN = "admin"      # controls settings, reference documents (tax rules, factsheets)
    ADVISOR = "advisor"  # full access to the product features


class TokenError(Exception):
    """The token is missing, expired, signed wrongly, or for another audience."""


@dataclass(frozen=True)
class Principal:
    user_id: str
    role: Role


REQUIRED_CLAIMS = ["sub", "role", "exp", "iss", "aud"]


def verify_token(token: str, public_key: str, issuer: str, audience: str) -> Principal:
    try:
        claims = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            issuer=issuer,
            audience=audience,
            options={"require": REQUIRED_CLAIMS},
        )
    except jwt.PyJWTError as exc:
        raise TokenError(type(exc).__name__) from exc
    try:
        role = Role(claims["role"])
    except ValueError as exc:
        raise TokenError("unknown role") from exc
    return Principal(user_id=str(claims["sub"]), role=role)
