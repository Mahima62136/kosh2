from pydantic import field_validator

from kosh_common.settings import KoshSettings, unescape_pem


class Settings(KoshSettings):
    service_name: str = "auth-service"
    database_url: str = "postgresql+psycopg://auth_svc:kosh_dev_only@localhost:5433/auth_db"
    # RS256 signing key. Production sets it from a secret store. Dev may leave it empty:
    # a throw-away key is then generated at start-up, so tokens stop working after a restart.
    jwt_private_key: str | None = None
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    grant_max_days: int = 7
    rabbitmq_url: str | None = None

    @field_validator("jwt_private_key", check_fields=False)
    @classmethod
    def _unescape_private(cls, value: str | None) -> str | None:
        return unescape_pem(value)
