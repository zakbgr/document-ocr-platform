from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    max_upload_mb: int = 20
    app_version: str = "dev"          # Jenkins can set this to the image tag
    db_auto_create: bool = False      # local development only


settings = Settings()