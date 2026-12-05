import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session
from app.config import settings
from app.db import get_db
from app.repositories import document_repository as repo
from app.models import DocumentStatus
from app.schemas.document import DocumentOut, DocumentTextOut
from app.services.document_service import (
    UploadValidationError,
    build_object_key,
    validate_pdf,
)
from app.services.queue_service import QueueError, QueueService, get_queue_service
from app.services.storage_service import StorageError, StorageService, get_storage

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    storage: StorageService = Depends(get_storage),
    queue: QueueService = Depends(get_queue_service),
):
    max_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)
    try:
        filename = validate_pdf(file.filename, content, max_bytes)
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    doc_id = uuid.uuid4()
    key = build_object_key(doc_id)

    # 1) store the file
    try:
        storage.upload_pdf(key, content)
    except StorageError:
        raise HTTPException(status_code=503, detail="Storage service unavailable")

    # 2) create the row (UPLOADED)
    try:
        doc = repo.create(db, doc_id, filename, key)
    except Exception:
        db.rollback()
        storage.delete(key)  # do not leave an orphan file behind
        raise

    # 3) mark it QUEUED, then 4) put the job in Redis.
    # The status changes first, so a fast worker always finds QUEUED.
    repo.mark_queued(db, doc_id)
    try:
        queue.enqueue_document(str(doc_id))
    except QueueError:
        repo.revert_to_uploaded(db, doc_id)  # never claim QUEUED without a job
        raise HTTPException(
            status_code=503,
            detail="Queue service unavailable: the document was stored but not queued",
        )

    db.refresh(doc)
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return repo.list_documents(db, limit, offset)


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: uuid.UUID, db: Session = Depends(get_db)):
    doc = repo.get(db, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/{doc_id}/text", response_model=DocumentTextOut)
def get_document_text(doc_id: uuid.UUID, db: Session = Depends(get_db)):
    doc = repo.get(db, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.status != DocumentStatus.COMPLETED.value:
        detail = f"The text is not available: the document is {doc.status}"
        if doc.status == DocumentStatus.FAILED.value and doc.error_message:
            detail += f" ({doc.error_message})"
        raise HTTPException(status_code=409, detail=detail)
    return DocumentTextOut(id=doc.id, filename=doc.filename, text=doc.extracted_text or "")