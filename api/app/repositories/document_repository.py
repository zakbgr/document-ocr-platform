import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document


def create(db: Session, doc_id: uuid.UUID, filename: str, object_key: str) -> Document:
    doc = Document(id=doc_id, filename=filename, object_key=object_key)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def get(db: Session, doc_id: uuid.UUID) -> Document | None:
    return db.get(Document, doc_id)


def list_documents(db: Session, limit: int = 50, offset: int = 0) -> list[Document]:
    stmt = select(Document).order_by(Document.created_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt))