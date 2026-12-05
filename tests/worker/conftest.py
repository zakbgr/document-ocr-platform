import os

# Throwaway configuration so tests never touch real services
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["MINIO_ACCESS_KEY"] = "test"
os.environ["MINIO_SECRET_KEY"] = "test"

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
    yield Session
    Base.metadata.drop_all(engine)


@pytest.fixture()
def fake_pipeline(monkeypatch):
    """Replace MinIO and Tesseract: the job logic is tested alone."""

    class Pipeline:
        downloads = []
        text = "recognized text"
        download_error = None
        ocr_error = None

    pipeline = Pipeline()
    pipeline.downloads = []

    def download(key):
        if pipeline.download_error:
            raise pipeline.download_error
        pipeline.downloads.append(key)
        return b"%PDF-fake"

    def to_text(pdf_bytes):
        if pipeline.ocr_error:
            raise pipeline.ocr_error
        return pipeline.text

    monkeypatch.setattr(tasks.storage, "download_pdf", download)
    monkeypatch.setattr(tasks.ocr, "pdf_to_text", to_text)
    return pipeline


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