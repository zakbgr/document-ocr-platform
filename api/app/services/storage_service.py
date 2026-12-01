import io
import logging
from functools import lru_cache

from minio import Minio
from app.config import settings

logger = logging.getLogger(__name__)


class StorageError(Exception):
        pass


class StorageService:
        def __init__(self, client: Minio, bucket: str):
            self.client = client
            self.bucket = bucket
            self._bucket_ready = False

        def _ensure_bucket(self):
            if not self._bucket_ready:
                if not self.client.bucket_exists(self.bucket):
                    self.client.make_bucket(self.bucket)
                self._bucket_ready = True

        def upload_pdf(self, key: str, content: bytes) -> None:
            try:
                self._ensure_bucket()
                self.client.put_object(
                    self.bucket,
                    key,
                    io.BytesIO(content),
                    length=len(content),
                    content_type="application/pdf",
                )
            except Exception as exc:
                raise StorageError(f"Could not store {key}") from exc

        def delete(self, key: str) -> None:
            try:
                self.client.remove_object(self.bucket, key)
            except Exception:
                logger.exception("Could not delete object %s", key)


@lru_cache
def get_storage() -> StorageService:
        client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        return StorageService(client, settings.minio_bucket)