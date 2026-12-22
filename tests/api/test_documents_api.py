import uuid
import pytest

PDF = ("invoice.pdf", b"%PDF-1.4 test content", "application/pdf")


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "version" in r.json()


def test_upload_valid_pdf(client):
    r = client.post("/documents", files={"file": PDF})
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "QUEUED"
    assert body["filename"] == "invoice.pdf"


def test_upload_rejects_non_pdf(client):
    r = client.post("/documents", files={"file": ("note.txt", b"hello", "text/plain")})
    assert r.status_code == 415


def test_upload_rejects_fake_pdf(client):
    r = client.post("/documents", files={"file": ("fake.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 415


def test_upload_rejects_empty_file(client):
    r = client.post("/documents", files={"file": ("empty.pdf", b"", "application/pdf")})
    assert r.status_code == 400


def test_upload_rejects_too_large_file(client):
    big = b"%PDF-" + b"0" * (1024 * 1024)  # over the 1 MB test limit
    r = client.post("/documents", files={"file": ("big.pdf", big, "application/pdf")})
    assert r.status_code == 413


def test_list_and_get_document(client):
    created = client.post("/documents", files={"file": PDF}).json()
    listing = client.get("/documents").json()
    assert len(listing) == 1
    r = client.get(f"/documents/{created['id']}")
    assert r.status_code == 200
    assert r.json()["id"] == created["id"]


def test_get_unknown_document(client):
    r = client.get(f"/documents/{uuid.uuid4()}")
    assert r.status_code == 404


# ---- Day 2: storage


def test_upload_stores_file_in_storage(client, storage):
    body = client.post("/documents", files={"file": PDF}).json()
    assert f"{body['id']}/original.pdf" in storage.objects


def test_upload_returns_503_when_storage_is_down(client, storage):
    storage.fail = True
    r = client.post("/documents", files={"file": PDF})
    assert r.status_code == 503
    assert client.get("/documents").json() == []


def test_db_failure_removes_stored_file(client, storage, monkeypatch):
    from app.routes import documents

    def boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(documents.repo, "create", boom)
    with pytest.raises(RuntimeError):
        client.post("/documents", files={"file": PDF})
    assert storage.objects == {}


# ---- Day 3: queue


def test_upload_enqueues_the_document_id(client, queue):
    body = client.post("/documents", files={"file": PDF}).json()
    assert body["status"] == "QUEUED"
    assert queue.jobs == [body["id"]]


def test_upload_returns_503_when_queue_is_down(client, queue, storage):
    queue.fail = True
    r = client.post("/documents", files={"file": PDF})
    assert r.status_code == 503
    listing = client.get("/documents").json()
    assert len(listing) == 1
    assert listing[0]["status"] == "UPLOADED"  # never QUEUED without a job
    assert queue.jobs == []
    assert len(storage.objects) == 1  # the file is kept


# ---- Day 4: text endpoint


def test_text_of_unknown_document(client):
    r = client.get(f"/documents/{uuid.uuid4()}/text")
    assert r.status_code == 404


def test_text_is_not_available_while_queued(client):
    doc = client.post("/documents", files={"file": PDF}).json()
    r = client.get(f"/documents/{doc['id']}/text")
    assert r.status_code == 409
    assert "QUEUED" in r.json()["detail"]


def test_text_of_completed_document(client, update_document):
    doc = client.post("/documents", files={"file": PDF}).json()
    update_document(doc["id"], status="COMPLETED", extracted_text="Hello invoice")
    r = client.get(f"/documents/{doc['id']}/text")
    assert r.status_code == 200
    assert r.json() == {"id": doc["id"], "filename": "invoice.pdf", "text": "Hello invoice"}


def test_text_of_completed_document_without_text_is_empty(client, update_document):
    doc = client.post("/documents", files={"file": PDF}).json()
    update_document(doc["id"], status="COMPLETED", extracted_text=None)
    r = client.get(f"/documents/{doc['id']}/text")
    assert r.status_code == 200
    assert r.json()["text"] == ""


def test_text_of_failed_document_explains_why(client, update_document):
    doc = client.post("/documents", files={"file": PDF}).json()
    update_document(doc["id"], status="FAILED", error_message="The PDF cannot be read")
    r = client.get(f"/documents/{doc['id']}/text")
    assert r.status_code == 409
    assert "FAILED" in r.json()["detail"]
    assert "The PDF cannot be read" in r.json()["detail"]