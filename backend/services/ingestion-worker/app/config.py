from kosh_common.settings import KoshSettings


class Settings(KoshSettings):
    service_name: str = "ingestion-worker"
    rabbitmq_url: str | None = None
    minio_endpoint: str = "localhost:9010"
    minio_access_key: str = "kosh_minio"
    minio_secret_key: str = "kosh_minio_dev_only"
    minio_bucket: str = "kosh-documents"
    minio_secure: bool = False
    # Chunk size in characters. Overlap keeps a sentence that straddles a boundary findable in both chunks.
    chunk_chars: int = 1000
    chunk_overlap: int = 150
