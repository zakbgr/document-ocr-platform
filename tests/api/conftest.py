import os

# Test configuration must be set before importing application settings.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DB_AUTO_CREATE"] = "false"
os.environ["MAX_UPLOAD_MB"] = "1"
os.environ["MINIO_ACCESS_KEY"] = "test"
os.environ["MINIO_SECRET_KEY"] = "test"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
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


@pytest.fixture()
def storage():
    return FakeStorage()


@pytest.fixture()
def client(storage):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_storage] = lambda: storage

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
