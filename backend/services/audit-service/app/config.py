from kosh_common.settings import KoshSettings


class Settings(KoshSettings):
    service_name: str = "audit-service"
    database_url: str = "postgresql+psycopg://audit_svc:kosh_dev_only@localhost:5433/audit_db"
    rabbitmq_url: str | None = None
