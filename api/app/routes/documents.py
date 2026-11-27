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

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    max_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)
    try:
        filename = validate_pdf(file.filename, content, max_bytes)
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    doc_id = uuid.uuid4()
    return repo.create(db, doc_id, filename, build_object_key(doc_id))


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