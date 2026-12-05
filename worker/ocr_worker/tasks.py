import logging
import time
import uuid

from sqlalchemy import update
from sqlalchemy.orm import Session

from ocr_worker.config import settings
from ocr_worker.db import SessionLocal
from ocr_worker.models import Document, DocumentStatus, utcnow

logger = logging.getLogger(__name__)

MAX_ERROR_MESSAGE_LEN = 1000


# --- State Transitions ---


def claim_document(db: Session, doc_id: uuid.UUID) -> bool:
    """Atomically transition QUEUED -> PROCESSING; returns False if unavailable."""
    now = utcnow()
    result = db.execute(
        update(Document)
        .where(
            Document.id == doc_id,
            Document.status == DocumentStatus.QUEUED.value,
        )
        .values(
            status=DocumentStatus.PROCESSING.value,
            processing_started_at=now,
            updated_at=now,
        )
    )
    db.commit()
    return result.rowcount == 1


def finish_document(
    db: Session,
    doc_id: uuid.UUID,
    status: DocumentStatus,
    text: str | None = None,
    error: str | None = None,
) -> None:
    """Transition PROCESSING -> COMPLETED or FAILED and record timestamps."""
    now = utcnow()
    db.execute(
        update(Document)
        .where(
            Document.id == doc_id,
            Document.status == DocumentStatus.PROCESSING.value,
        )
        .values(
            status=status.value,
            extracted_text=text,
            error_message=error,
            processing_finished_at=now,
            updated_at=now,
        )
    )
    db.commit()


# --- OCR Execution ---


def run_ocr(db: Session, doc_id: uuid.UUID) -> str:
    """Day 3: fake OCR. Day 4 replaces this with MinIO download + Tesseract."""
    doc = db.get(Document, doc_id)
    time.sleep(settings.fake_ocr_seconds)
    filename = doc.filename if doc is not None else str(doc_id)
    return f"[FAKE OCR] extracted text of {filename}"


# --- Job Entrypoint ---


def process_document(document_id: str) -> None:
    """RQ worker entrypoint; payload carries only the document ID."""
    doc_id = uuid.UUID(document_id)
    with SessionLocal() as db:
        if not claim_document(db, doc_id):
            logger.info(
                "Skipping %s: not QUEUED (duplicate, unknown or already handled)",
                doc_id,
            )
            return

        logger.info("Processing %s", doc_id)
        try:
            text = run_ocr(db, doc_id)
            finish_document(db, doc_id, DocumentStatus.COMPLETED, text=text)
            logger.info("Completed %s", doc_id)
        except Exception as exc:
            logger.exception("Processing failed for %s", doc_id)
            db.rollback()
            truncated_error = str(exc)[:MAX_ERROR_MESSAGE_LEN]
            finish_document(
                db,
                doc_id,
                DocumentStatus.FAILED,
                error=truncated_error,
            )