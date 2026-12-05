from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_host: str = "localhost"
    redis_port: int = 6379
    queue_name: str = "ocr"
    job_timeout: int = 600            # seconds allowed for one OCR job
    job_retries: int = 3              # automatic retries after a temporary failure
    retry_backoff_seconds: int = 2    # pause before a retry: 2, 4, 8 ... seconds (max 30)

    stale_processing_seconds: int = 900   # PROCESSING for longer than this: the worker died
    requeue_after_seconds: int = 600      # QUEUED for longer than this: send the job again
    recovery_interval_seconds: int = 60   # how often the recovery check runs
    abandoned_after_seconds: int = 3600   # UPLOADED for longer than this: it was never queued

    log_level: str = "INFO"

    minio_endpoint: str = "localhost:9000"
    minio_access_key: str
    minio_secret_key: str
    minio_bucket: str = "documents"
    minio_secure: bool = False

    ocr_language: str = "eng"         # Tesseract language pack
    ocr_dpi: int = 200                # resolution used to render the pages
    max_pages: int = 20               # longer PDFs are refused (FAILED)
    tesseract_cmd: str = ""           # Windows only: full path of tesseract.exe
    poppler_path: str = ""            # Windows only: folder that contains pdftoppm.exe


settings = Settings()