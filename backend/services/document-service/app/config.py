from kosh_common.settings import KoshSettings


class Settings(KoshSettings):
    service_name: str = "document-service"
    database_url: str = "postgresql+psycopg://document_svc:kosh_dev_only@localhost:5433/document_db"
    rabbitmq_url: str | None = None
    max_upload_bytes: int = 25 * 1024 * 1024

    minio_endpoint: str = "localhost:9011"
    minio_access_key: str = "kosh_minio"
    minio_secret_key: str = "kosh_minio_dev_only"
    minio_bucket: str = "kosh-documents"
    minio_secure: bool = False
