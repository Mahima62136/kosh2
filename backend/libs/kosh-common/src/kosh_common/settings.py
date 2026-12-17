"""Settings read from environment variables. Services subclass KoshSettings to add their own."""

from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def unescape_pem(value: str | None) -> str | None:
    """A PEM key fits on one line in an env file if its newlines are written as \\n. Undo that here."""
    if value and "\\n" in value and "-----BEGIN" in value:
        return value.replace("\\n", "\n")
    return value


class KoshSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = Field(min_length=1)
    app_env: Literal["dev", "test", "production"] = "dev"
    log_level: str = "INFO"

    # RS256 public key (PEM) from auth-service. Every service verifies user tokens with it.
    jwt_public_key: str | None = None
    jwt_issuer: str = "kosh-auth"
    jwt_audience: str = "kosh"

    # OpenTelemetry collector (for example Jaeger's OTLP endpoint). Tracing is off when unset.
    otlp_endpoint: str | None = None

    @field_validator("jwt_public_key", check_fields=False)
    @classmethod
    def _unescape_pem(cls, value: str | None) -> str | None:
        return unescape_pem(value)

    @model_validator(mode="after")
    def _require_auth_key_outside_dev(self) -> "KoshSettings":
        if self.app_env == "production" and not self.jwt_public_key:
            raise ValueError("JWT_PUBLIC_KEY must be set when APP_ENV=production")
        return self
