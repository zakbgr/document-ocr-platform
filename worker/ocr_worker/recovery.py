import logging
from datetime import datetime, timedelta

from rq import Retry
from sqlalchemy import select, update

from ocr_worker.config import settings
from ocr_worker.models import Document, DocumentStatus, utcnow
from ocr_worker.tasks import process_document

logger = logging.getLogger(__name__)


def _enqueue(queue, doc_id) -> bool:
    try:
        retry = Retry(max=settings.job_retries) if settings.job_retries > 0 else None
        queue.enqueue(process_document, str(doc_id), job_timeout=settings.job_timeout, retry=retry)
        return True
    except Exception:
        logger.exception("Could not enqueue %s during recovery", doc_id, extra={"document_id": str(doc_id)})
        return False


def recover_stale_documents(db, queue, now: datetime | None = None) -> dict:
    """Repair documents that no worker is going to finish.

    1. PROCESSING for too long: the worker died. The document goes back to QUEUED and
       a new job is sent.
    2. QUEUED for too long: the job was lost (API crash, Redis restart) or is waiting in
       a long backlog. A new job is sent. A duplicate job is harmless, because the worker
       claims a document atomically. updated_at is refreshed, so the same document is
       sent again at most once per requeue_after_seconds.

    3. UPLOADED for too long: the API stored the file but the job was never queued
       (Redis was down and the client received a 503, or the API stopped in between).
       Nobody is waiting for it, so it becomes FAILED with a clear reason. This keeps
       the "pending" monitoring numbers meaningful.

    Every change is a conditional UPDATE, so several workers can run this at the same
    time and each document is recovered only once.
    """
    now = now or utcnow()
    result = {"reclaimed": 0, "requeued": 0, "abandoned": 0, "errors": 0}
    stale_before = now - timedelta(seconds=settings.stale_processing_seconds)
    waiting_before = now - timedelta(seconds=settings.requeue_after_seconds)
    abandoned_before = now - timedelta(seconds=settings.abandoned_after_seconds)

    processing = select(Document.id).where(
        Document.status == DocumentStatus.PROCESSING.value,
        Document.processing_started_at < stale_before,
    )
    for doc_id in db.scalars(processing).all():
        changed = db.execute(
            update(Document)
            .where(
                Document.id == doc_id,
                Document.status == DocumentStatus.PROCESSING.value,
                Document.processing_started_at < stale_before,
            )
            .values(status=DocumentStatus.QUEUED.value, processing_started_at=None, updated_at=now)
        ).rowcount
        db.commit()
        if changed == 1:
            if _enqueue(queue, doc_id):
                result["reclaimed"] += 1
                logger.warning("Recovered a stale PROCESSING document", extra={"document_id": str(doc_id)})
            else:
                result["errors"] += 1

    queued = select(Document.id).where(
        Document.status == DocumentStatus.QUEUED.value,
        Document.updated_at < waiting_before,
    )
    for doc_id in db.scalars(queued).all():
        changed = db.execute(
            update(Document)
            .where(
                Document.id == doc_id,
                Document.status == DocumentStatus.QUEUED.value,
                Document.updated_at < waiting_before,
            )
            .values(updated_at=now)
        ).rowcount
        db.commit()
        if changed == 1:
            if _enqueue(queue, doc_id):
                result["requeued"] += 1
                logger.warning("Sent again a document waiting in QUEUED", extra={"document_id": str(doc_id)})
            else:
                result["errors"] += 1

    uploaded = select(Document.id).where(
        Document.status == DocumentStatus.UPLOADED.value,
        Document.updated_at < abandoned_before,
    )
    for doc_id in db.scalars(uploaded).all():
        changed = db.execute(
            update(Document)
            .where(
                Document.id == doc_id,
                Document.status == DocumentStatus.UPLOADED.value,
                Document.updated_at < abandoned_before,
            )
            .values(
                status=DocumentStatus.FAILED.value,
                error_message="The upload was never queued (queue unavailable or API interrupted)",
                updated_at=now,
            )
        ).rowcount
        db.commit()
        if changed == 1:
            result["abandoned"] += 1
            logger.warning("Marked an abandoned upload as FAILED", extra={"document_id": str(doc_id)})
    return result