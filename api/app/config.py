from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    max_upload_mb: int = 20
    app_version: str = "dev"          # Jenkins can set this to the image tag
    db_auto_create: bool = False      # local development only

    minio_endpoint: str = "localhost:9000"
    minio_access_key: str
    minio_secret_key: str
    minio_bucket: str = "documents"
    minio_secure: bool = False

    redis_host: str = "localhost"
    redis_port: int = 6379
    queue_name: str = "ocr"
    job_timeout: int = 600            # seconds allowed for one OCR job
    job_retries: int = 3              # automatic retries after a temporary failure

    log_level: str = "INFO"


settings = Settings()