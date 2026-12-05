import logging
from functools import lru_cache

from redis import Redis
from rq import Queue

from app.config import settings

logger = logging.getLogger(__name__)

# --- Constants ---

# The API jamais yb3t lcode te3 l worker, yb3t just l path ta3 la fonction.
TASK_PATH = "ocr_worker.tasks.process_document"
REDIS_SOCKET_TIMEOUT_SECONDS = 2


# --- Exceptions ---


class QueueError(Exception):
    """Raised when a job cannot be queued."""


# --- Service ---


class QueueService:
    """Service layer for enqueueing background jobs into RQ."""

    def __init__(self, queue: Queue, job_timeout: int) -> None:
        self.queue = queue
        self.job_timeout = job_timeout

    def enqueue_document(self, document_id: str) -> None:
        """Enqueue a document processing job carrying only the document ID."""
        try:
            self.queue.enqueue(
                TASK_PATH,
                document_id,
                job_timeout=self.job_timeout,
            )
        except Exception as exc:
            raise QueueError("Could not enqueue the document") from exc


# --- Factory ---


@lru_cache
def get_queue_service() -> QueueService:
    """Create and cache a singleton QueueService instance."""
    connection = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        socket_connect_timeout=REDIS_SOCKET_TIMEOUT_SECONDS,
        socket_timeout=REDIS_SOCKET_TIMEOUT_SECONDS,
    )
    queue = Queue(settings.queue_name, connection=connection)
    return QueueService(queue=queue, job_timeout=settings.job_timeout)