import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Document, DocumentStatus, utcnow

DEFAULT_LIST_LIMIT = 50
DEFAULT_LIST_OFFSET = 0


# --- Read & Create ---


def create(
    db: Session,
    doc_id: uuid.UUID,
    filename: str,
    object_key: str,
) -> Document:
    """Persist a new document record and return the refreshed entity."""
    doc = Document(id=doc_id, filename=filename, object_key=object_key)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def get(db: Session, doc_id: uuid.UUID) -> Document | None:
    """Fetch a single document by ID, or None if not found."""
    return db.get(Document, doc_id)


def list_documents(
    db: Session,
    limit: int = DEFAULT_LIST_LIMIT,
    offset: int = DEFAULT_LIST_OFFSET,
) -> list[Document]:
    """Return documents ordered from newest to oldest with pagination."""
    stmt = (
        select(Document)
        .order_by(Document.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


# --- Status Transitions ---


def mark_queued(db: Session, doc_id: uuid.UUID) -> bool:
    """Transition UPLOADED -> QUEUED; returns False if status was not UPLOADED."""
    result = db.execute(
        update(Document)
        .where(
            Document.id == doc_id,
            Document.status == DocumentStatus.UPLOADED.value,
        )
        .values(status=DocumentStatus.QUEUED.value, updated_at=utcnow())
    )
    db.commit()
    return result.rowcount == 1


def revert_to_uploaded(db: Session, doc_id: uuid.UUID) -> None:
    """Compensating transition QUEUED -> UPLOADED when enqueueing fails."""
    db.execute(
        update(Document)
        .where(
            Document.id == doc_id,
            Document.status == DocumentStatus.QUEUED.value,
        )
        .values(status=DocumentStatus.UPLOADED.value, updated_at=utcnow())
    )
    db.commit()