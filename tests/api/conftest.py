import os

# Throwaway configuration so tests never touch real services
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DB_AUTO_CREATE"] = "false"
os.environ["MAX_UPLOAD_MB"] = "1"
os.environ["MINIO_ACCESS_KEY"] = "test"
os.environ["MINIO_SECRET_KEY"] = "test"

import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from app.models import Document
from app.services.queue_service import QueueError, get_queue_service
from app.services.storage_service import StorageError, get_storage


class FakeStorage:
    def __init__(self):
        self.objects = {}
        self.fail = False

    def upload_pdf(self, key, content):
        if self.fail:
            raise StorageError("storage down")
        self.objects[key] = content

    def delete(self, key):
        self.objects.pop(key, None)


class FakeQueue:
    def __init__(self):
        self.jobs = []
        self.fail = False

    def enqueue_document(self, document_id):
        if self.fail:
            raise QueueError("redis down")
        self.jobs.append(document_id)


@pytest.fixture()
def storage():
    return FakeStorage()


@pytest.fixture()
def queue():
    return FakeQueue()


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.drop_all(engine)


@pytest.fixture()
def client(storage, queue, session_factory):
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_queue_service] = lambda: queue
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def update_document(session_factory):
    """Change columns of a row directly, to simulate what the worker does."""
    def _update(doc_id, **fields):
        with session_factory() as db:
            doc = db.get(Document, uuid.UUID(doc_id))
            for key, value in fields.items():
                setattr(doc, key, value)
            db.commit()

    return _update