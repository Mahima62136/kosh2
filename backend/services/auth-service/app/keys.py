"""RS256 key handling. Production: both keys come from the environment. Dev with no key: one is generated."""

import hashlib
import logging

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from kosh_common.settings import KoshSettings

log = logging.getLogger(__name__)


def load_keys(settings: KoshSettings, private_pem: str | None) -> tuple[str, str]:
    if private_pem is None:
        if settings.app_env == "production":
            raise RuntimeError("JWT_PRIVATE_KEY must be set in production")
        log.warning("no JWT_PRIVATE_KEY: generating a dev-only key; tokens will not survive a restart")
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private_pem = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ).decode()
    private = serialization.load_pem_private_key(private_pem.encode(), password=None)
    derived_public = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    if settings.jwt_public_key and settings.jwt_public_key.strip() != derived_public.strip():
        raise RuntimeError("JWT_PUBLIC_KEY does not match JWT_PRIVATE_KEY")
    return private_pem, derived_public


def key_id(public_pem: str) -> str:
    return hashlib.sha256(public_pem.encode()).hexdigest()[:16]
