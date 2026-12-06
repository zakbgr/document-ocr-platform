import logging
from functools import lru_cache

from minio import Minio

from ocr_worker.config import settings

logger = logging.getLogger(__name__)


class StorageError(Exception):
    pass


@lru_cache
def get_client() -> Minio:
    return Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )


def download_pdf(object_key: str) -> bytes:
    """Read the original PDF from MinIO."""
    try:
        response = get_client().get_object(settings.minio_bucket, object_key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()
    except Exception as exc:
        logger.exception("MinIO download failed for %s", object_key)
        raise StorageError(f"Could not download {object_key} from storage") from exc