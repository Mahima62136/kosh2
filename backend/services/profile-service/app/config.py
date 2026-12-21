from kosh_common.settings import KoshSettings


class Settings(KoshSettings):
    service_name: str = "profile-service"
    database_url: str = "postgresql+psycopg://profile_svc:kosh_dev_only@localhost:5433/profile_db"
    rabbitmq_url: str | None = None
