from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
 model_config = SettingsConfigDict(env_file=".env", extra="ignore")
 database_url: str
 redis_host: str = "localhost"
 redis_port: int = 6379
 queue_name: str = "ocr"
 minio_endpoint: str = "localhost:9000"
 minio_access_key: str
 minio_secret_key: str
 minio_bucket: str = "documents"
 minio_secure: bool = False
 ocr_language: str = "eng" # Tesseract language pack
 ocr_dpi: int = 200 # resolution used to render the pages
 max_pages: int = 20 # longer PDFs are refused (FAILED)
 tesseract_cmd: str = "" # Windows only: full path of tesseract.exe
 poppler_path: str = "" # Windows only: folder that contains pdftoppm.exe
settings = Settings()
