import logging
import os
import threading
import time

from redis import Redis
from rq import Queue, SimpleWorker, Worker
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from ocr_worker.config import settings
from ocr_worker.db import make_engine
from ocr_worker.logging_config import setup_logging
from ocr_worker.recovery import recover_stale_documents

setup_logging(settings.log_level)
logger = logging.getLogger("ocr_worker.run")


def build_worker(queue: Queue, connection: Redis):
    if os.name == "nt":
        # RQ cannot fork on Windows: run the jobs inside this process.
        # Local development only. In Linux containers the normal Worker is used.
        from rq.timeouts import TimerDeathPenalty

        class WindowsWorker(SimpleWorker):
            death_penalty_class = TimerDeathPenalty

        return WindowsWorker([queue], connection=connection)
    return Worker([queue], connection=connection)


def recovery_loop() -> None:
    """Background thread: repairs stale documents now and then.

    It has its own database engine (no connection pool) and its own Redis connection,
    so nothing is shared with the jobs, even when the worker forks.
    """
    sessions = sessionmaker(bind=make_engine(poolclass=NullPool), autoflush=False, autocommit=False)
    queue = Queue(
        settings.queue_name,
        connection=Redis(host=settings.redis_host, port=settings.redis_port),
    )
    while True:
        try:
            with sessions() as db:
                result = recover_stale_documents(db, queue)
            if any(result.values()):
                logger.info("Recovery check: %s", result)
        except Exception:
            logger.exception("Recovery check failed")
        time.sleep(settings.recovery_interval_seconds)


def main():
    connection = Redis(host=settings.redis_host, port=settings.redis_port)
    queue = Queue(settings.queue_name, connection=connection)
    threading.Thread(target=recovery_loop, daemon=True, name="recovery").start()
    logger.info("Waiting for jobs on queue '%s'", settings.queue_name)
    build_worker(queue, connection).work()


if __name__ == "__main__":
    main()