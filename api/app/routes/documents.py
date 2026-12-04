import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.repositories import document_repository as repo
from app.schemas.document import DocumentOut
from app.services.document_service import (
    UploadValidationError,
    build_object_key,
    validate_pdf,
)
from app.services.queue_service import QueueError, QueueService, get_queue_service
from app.services.storage_service import StorageError, StorageService, get_storage

BYTES_PER_MB = 1024 * 1024
DEFAULT_PAGE_LIMIT = 50
DEFAULT_PAGE_OFFSET = 0

router = APIRouter(prefix="/documents", tags=["documents"])


# --- Internal Helpers ---


def _get_max_upload_bytes() -> int:
    """Compute the maximum allowed upload size in bytes."""
    return settings.max_upload_mb * BYTES_PER_MB


async def _read_and_validate_upload(file: UploadFile, max_bytes: int) -> tuple[str, bytes]:
    """Read upload payload up to one byte over the limit and validate the PDF."""
    content = await file.read(max_bytes + 1)
    try:
        filename = validate_pdf(file.filename, content, max_bytes)
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return filename, content


def _persist_document_record(
    db: Session,
    doc_id: uuid.UUID,
    filename: str,
    key: str,
    storage: StorageService,
):
    """Create the initial UPLOADED database row, cleaning up storage on failure."""
    try:
        return repo.create(db, doc_id, filename, key)
    except Exception:
        db.rollback()
        storage.delete(key)  # Do not leave an orphan file behind.
        raise


def _enqueue_document_job(
    db: Session,
    doc_id: uuid.UUID,
    queue: QueueService,
) -> None:
    """Mark document QUEUED before enqueueing so fast workers see QUEUED state."""
    repo.mark_queued(db, doc_id)
    try:
        queue.enqueue_document(str(doc_id))
    except QueueError as exc:
        repo.revert_to_uploaded(db, doc_id)  # Never claim QUEUED without a job.
        raise HTTPException(
            status_code=503,
            detail="Queue service unavailable: the document was stored but not queued",
        ) from exc


    # --- Endpoints ---


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    storage: StorageService = Depends(get_storage),
    queue: QueueService = Depends(get_queue_service),
) -> DocumentOut:
    """Validate, store, persist, and queue a new PDF document."""
    max_bytes = _get_max_upload_bytes()
    filename, content = await _read_and_validate_upload(file, max_bytes)

    doc_id = uuid.uuid4()
    key = build_object_key(doc_id)

    try:
        storage.upload_pdf(key, content)
    except StorageError as exc:
        raise HTTPException(status_code=503, detail="Storage service unavailable") from exc

    doc = _persist_document_record(db, doc_id, filename, key, storage)
    _enqueue_document_job(db, doc_id, queue)

    db.refresh(doc)
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(
    limit: int = Query(DEFAULT_PAGE_LIMIT, ge=1, le=100),
    offset: int = Query(DEFAULT_PAGE_OFFSET, ge=0),
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    """List documents with pagination."""
    return repo.list_documents(db, limit, offset)


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(
    doc_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Retrieve a single document by ID."""
    doc = repo.get(db, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc