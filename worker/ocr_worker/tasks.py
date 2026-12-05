import logging
import uuid
from sqlalchemy import update
from ocr_worker import ocr, storage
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


def process_document(document_id: str) -> None:
    """Job executed by the RQ worker. The message only contains the document id."""
    doc_id = uuid.UUID(document_id)
    with SessionLocal() as db:
        if not claim_document(db, doc_id):
            logger.info("Skipping %s: not QUEUED (duplicate, unknown or already handled)", doc_id)
            return

        logger.info("Processing %s", doc_id)
        try:
            text = run_ocr(db, doc_id)
            finish_document(db, doc_id, DocumentStatus.COMPLETED, text=text)
            logger.info("Completed %s", doc_id)
        except Exception as exc:
            if isinstance(exc, (ocr.OcrError, storage.StorageError)):
                logger.warning("Processing failed for %s: %s", doc_id, exc)  # expected problem
            else:
                logger.exception("Unexpected error while processing %s", doc_id)
            db.rollback()
            finish_document(db, doc_id, DocumentStatus.FAILED, error=str(exc)[:1000])