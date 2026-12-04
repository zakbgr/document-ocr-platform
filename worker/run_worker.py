import logging
import os

from redis import Redis
from rq import Queue, SimpleWorker, Worker

from ocr_worker.config import settings

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"

logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


# --- Worker Factory ---


def build_worker(queue: Queue, connection: Redis) -> Worker:
    """Build an RQ worker suited to the current OS (SimpleWorker on Windows)."""
    if os.name == "nt":
        # RQ cannot fork on Windows: run jobs in-process for local development.
        # Linux containers use the standard forking Worker.
        from rq.timeouts import TimerDeathPenalty

        class WindowsWorker(SimpleWorker):
            """Non-forking RQ worker for Windows environments."""

            death_penalty_class = TimerDeathPenalty

        return WindowsWorker([queue], connection=connection)

    return Worker([queue], connection=connection)


# --- Entrypoint ---


def main() -> None:
    """Connect to Redis, create the target queue, and start the worker loop."""
    connection = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
    )
    queue = Queue(settings.queue_name, connection=connection)
    logger.info("Waiting for jobs on queue '%s'", settings.queue_name)
    build_worker(queue, connection).work()


if __name__ == "__main__":
    main()