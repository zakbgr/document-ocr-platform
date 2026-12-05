import pytest
from ocr_worker import storage


class FakeResponse:
    def __init__(self):
        self.closed = False
        self.released = False

    def read(self):
        return b"%PDF-1.4 data"

    def close(self):
        self.closed = True

    def release_conn(self):
        self.released = True


class FakeClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def get_object(self, bucket, key):
        self.calls.append((bucket, key))
        if self.error:
            raise self.error
        return self.response


def test_download_reads_and_releases_the_connection(monkeypatch):
    response = FakeResponse()
    client = FakeClient(response)
    monkeypatch.setattr(storage, "get_client", lambda: client)
    assert storage.download_pdf("abc/original.pdf") == b"%PDF-1.4 data"
    assert client.calls == [("documents", "abc/original.pdf")]
    assert response.closed and response.released


def test_download_error_becomes_storage_error(monkeypatch):
    monkeypatch.setattr(storage, "get_client", lambda: FakeClient(error=RuntimeError("minio down")))
    with pytest.raises(storage.StorageError):
        storage.download_pdf("abc/original.pdf")