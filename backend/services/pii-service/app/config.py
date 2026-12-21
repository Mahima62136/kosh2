"""PII service settings."""

from kosh_common.settings import KoshSettings


class Settings(KoshSettings):
    service_name: str = "pii-service"
