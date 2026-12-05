import logging
from functools import lru_cache

from redis import Redis
from rq import Queue, Retry

from app.config import settings

logger = logging.getLogger(__name__)

# The API never imports the worker code: it only sends the function's path.
TASK_PATH = "ocr_worker.tasks.process_document"


class QueueError(Exception):
    pass


class QueueService:
    def __init__(self, queue: Queue, job_timeout: int, job_retries: int = 0):
        self.queue = queue
        self.job_timeout = job_timeout
        self.job_retries = job_retries

    def enqueue_document(self, document_id: str) -> None:
        """Put one job in Redis. The message only carries the document id."""
        try:
            retry = Retry(max=self.job_retries) if self.job_retries > 0 else None
            self.queue.enqueue(
                TASK_PATH, document_id, job_timeout=self.job_timeout, retry=retry
            )
        except Exception as exc:
            raise QueueError("Could not enqueue the document") from exc


@lru_cache
def get_queue_service() -> QueueService:
    connection = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    return QueueService(
        Queue(settings.queue_name, connection=connection),
        settings.job_timeout,
        settings.job_retries,
    )