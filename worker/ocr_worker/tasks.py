import logging
import time
import uuid

from rq import get_current_job
from sqlalchemy import update

from ocr_worker import ocr, storage
from ocr_worker.config import settings
from ocr_worker.db import SessionLocal
from ocr_worker.models import Document, DocumentStatus, utcnow

logger = logging.getLogger(__name__)


def claim_document(db, doc_id: uuid.UUID) -> bool:
    """QUEUED -> PROCESSING in one atomic UPDATE.

    Only one worker can succeed, even with several replicas or a duplicate job.
    """
    now = utcnow()
    result = db.execute(
        update(Document)
        .where(Document.id == doc_id, Document.status == DocumentStatus.QUEUED.value)
        .values(
            status=DocumentStatus.PROCESSING.value,
            processing_started_at=now,
            updated_at=now,
        )
    )
    db.commit()
    return result.rowcount == 1


def release_document(db, doc_id: uuid.UUID) -> None:
    """PROCESSING -> QUEUED, so that the next attempt can claim the document again."""
    db.execute(
        update(Document)
        .where(Document.id == doc_id, Document.status == DocumentStatus.PROCESSING.value)
        .values(
            status=DocumentStatus.QUEUED.value,
            processing_started_at=None,
            updated_at=utcnow(),
        )
    )
    db.commit()


def finish_document(db, doc_id: uuid.UUID, status: DocumentStatus, text=None, error=None) -> None:
    """PROCESSING -> COMPLETED or FAILED."""
    now = utcnow()
    db.execute(
        update(Document)
        .where(Document.id == doc_id, Document.status == DocumentStatus.PROCESSING.value)
        .values(
            status=status.value,
            extracted_text=text,
            error_message=error,
            processing_finished_at=now,
            updated_at=now,
        )
    )
    db.commit()


def run_ocr(db, doc_id: uuid.UUID) -> str:
    """Download the PDF from MinIO and return its text."""
    doc = db.get(Document, doc_id)
    pdf_bytes = storage.download_pdf(doc.object_key)
    return ocr.pdf_to_text(pdf_bytes)


def attempts_left() -> int:
    """Retries RQ will still make if this run raises (0 outside RQ or on the last run)."""
    job = get_current_job()
    if job is None:
        return 0
    return job.retries_left or 0


def pause(seconds: float) -> None:
    time.sleep(seconds)


def process_document(document_id: str) -> None:
    """Job executed by the RQ worker. The message only contains the document id.

    - A problem with the document itself (OcrError) is permanent: FAILED at once.
    - Any other problem (MinIO, database, unexpected) is treated as temporary: the
      document goes back to QUEUED and the exception is raised so that RQ retries the
      job. When no retry is left, the document becomes FAILED.
    """
    doc_id = uuid.UUID(document_id)
    log = {"document_id": str(doc_id)}
    with SessionLocal() as db:
        if not claim_document(db, doc_id):
            logger.info("Skipped: not QUEUED (duplicate, unknown or already handled)", extra=log)
            return
        logger.info("Processing started", extra=log)
        try:
            text = run_ocr(db, doc_id)
            finish_document(db, doc_id, DocumentStatus.COMPLETED, text=text)
            logger.info("Processing completed", extra=log)
        except ocr.OcrError as exc:
            logger.warning("The document cannot be processed: %s", exc, extra=log)
            db.rollback()
            finish_document(db, doc_id, DocumentStatus.FAILED, error=str(exc)[:1000])
        except Exception as exc:
            db.rollback()
            left = attempts_left()
            if left > 0:
                logger.warning("Temporary problem (%s), %s retries left", exc, left, extra=log)
                release_document(db, doc_id)
                attempt = max(settings.job_retries - left, 0)
                pause(min(settings.retry_backoff_seconds * 2 ** attempt, 30))
                raise
            if isinstance(exc, storage.StorageError):
                logger.warning("Giving up: %s", exc, extra=log)
            else:
                logger.exception("Unexpected error, giving up", extra=log)
            finish_document(db, doc_id, DocumentStatus.FAILED, error=str(exc)[:1000])