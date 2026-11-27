import uuid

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
    assert body["status"] == "UPLOADED"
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