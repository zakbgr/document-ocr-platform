from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_REDIS_HOST = "localhost"
DEFAULT_REDIS_PORT = 6379
DEFAULT_QUEUE_NAME = "ocr"
DEFAULT_FAKE_OCR_SECONDS = 3


class Settings(BaseSettings):
    """Application configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    # Database
    database_url: str

    # Queue / Redis
    redis_host: str = DEFAULT_REDIS_HOST
    redis_port: int = DEFAULT_REDIS_PORT
    queue_name: str = DEFAULT_QUEUE_NAME

    # Processing (Day 3 placeholder; replaced by real OCR on Day 4)
    fake_ocr_seconds: int = DEFAULT_FAKE_OCR_SECONDS


settings = Settings()