import os
from collections.abc import Generator

# --- Test Environment ---

# Throwaway configuration so tests never touch real services.
TEST_ENV_DEFAULTS: dict[str, str] = {
    "DATABASE_URL": "sqlite://",
    "DB_AUTO_CREATE": "false",
    "MAX_UPLOAD_MB": "1",
    "MINIO_ACCESS_KEY": "test",
    "MINIO_SECRET_KEY": "test",
}
os.environ.update(TEST_ENV_DEFAULTS)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.queue_service import QueueError, get_queue_service  # noqa: E402
from app.services.storage_service import StorageError, get_storage  # noqa: E402

SQLITE_MEMORY_URL = "sqlite://"


# --- Test Doubles ---


class FakeStorage:
    """In-memory stand-in for StorageService used in tests."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail: bool = False

    def upload_pdf(self, key: str, content: bytes) -> None:
        if self.fail:
            raise StorageError("storage down")
        self.objects[key] = content

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


class FakeQueue:
    """In-memory stand-in for QueueService used in tests."""

    def __init__(self) -> None:
        self.jobs: list[str] = []
        self.fail: bool = False

    def enqueue_document(self, document_id: str) -> None:
        if self.fail:
            raise QueueError("redis down")
        self.jobs.append(document_id)


# --- Fixtures ---


@pytest.fixture()
def storage() -> FakeStorage:
    """Provide a fresh fake storage instance per test."""
    return FakeStorage()


@pytest.fixture()
def queue() -> FakeQueue:
    """Provide a fresh fake queue instance per test."""
    return FakeQueue()


def _create_test_session_factory():
    """Create an isolated in-memory SQLite session factory for a test run."""
    engine = create_engine(
        SQLITE_MEMORY_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )
    return engine, session_factory


@pytest.fixture()
def client(
    storage: FakeStorage,
    queue: FakeQueue,
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient backed by an isolated in-memory SQLite DB."""
    engine, testing_session_local = _create_test_session_factory()

    def override_get_db() -> Generator[Session, None, None]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_queue_service] = lambda: queue

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)