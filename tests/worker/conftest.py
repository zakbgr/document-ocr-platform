import os

# Throwaway configuration so tests never touch real services
os.environ["DATABASE_URL"] = "sqlite://"

import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from ocr_worker import tasks
from ocr_worker.db import Base
from ocr_worker.models import Document, DocumentStatus


@pytest.fixture()
def session_factory(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(tasks, "SessionLocal", Session)
    monkeypatch.setattr(tasks.settings, "fake_ocr_seconds", 0)
    yield Session
    Base.metadata.drop_all(engine)


@pytest.fixture()
def make_document(session_factory):
    def _make(status=DocumentStatus.QUEUED, text=None):
        doc_id = uuid.uuid4()
        with session_factory() as db:
            db.add(
                Document(
                    id=doc_id,
                    filename="invoice.pdf",
                    object_key=f"{doc_id}/original.pdf",
                    status=status.value,
                    extracted_text=text,
                )
            )
            db.commit()
        return doc_id

    return _make


@pytest.fixture()
def get_document(session_factory):
    def _get(doc_id):
        with session_factory() as db:
            doc = db.get(Document, doc_id)
            db.expunge(doc)
            return doc

    return _get