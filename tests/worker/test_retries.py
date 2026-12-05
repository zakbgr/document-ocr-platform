import pytest
from rq import Queue, Retry, SimpleWorker
from rq.timeouts import TimerDeathPenalty

from ocr_worker import ocr, storage, tasks


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    pauses = []
    monkeypatch.setattr(tasks, "pause", pauses.append)
    return pauses


def test_temporary_error_with_retries_left_puts_the_document_back(
    make_document, get_document, fake_pipeline, monkeypatch, no_waiting
):
    fake_pipeline.download_error = storage.StorageError("minio down")
    monkeypatch.setattr(tasks, "attempts_left", lambda: 2)
    doc_id = make_document()
    with pytest.raises(storage.StorageError):         # raised so that RQ retries the job
        tasks.process_document(str(doc_id))
    doc = get_document(doc_id)
    assert doc.status == "QUEUED"                     # ready for the next attempt
    assert doc.processing_started_at is None
    assert no_waiting                                  # a pause was requested


def test_temporary_error_without_retries_left_fails_the_document(
    make_document, get_document, fake_pipeline, monkeypatch
):
    fake_pipeline.download_error = storage.StorageError("Could not download x from storage")
    monkeypatch.setattr(tasks, "attempts_left", lambda: 0)
    doc_id = make_document()
    tasks.process_document(str(doc_id))
    doc = get_document(doc_id)
    assert doc.status == "FAILED"
    assert "Could not download" in doc.error_message


def test_problem_with_the_document_is_never_retried(make_document, get_document, fake_pipeline, monkeypatch):
    fake_pipeline.ocr_error = ocr.OcrError("The PDF cannot be read (corrupt or protected file)")
    monkeypatch.setattr(tasks, "attempts_left", lambda: 3)   # retries available, but useless
    doc_id = make_document()
    tasks.process_document(str(doc_id))                        # no exception
    assert get_document(doc_id).status == "FAILED"


def test_pause_grows_with_each_attempt(make_document, fake_pipeline, monkeypatch, no_waiting):
    fake_pipeline.download_error = storage.StorageError("down")
    monkeypatch.setattr(tasks.settings, "job_retries", 3)
    monkeypatch.setattr(tasks.settings, "retry_backoff_seconds", 2)
    for left in (3, 2, 1):
        monkeypatch.setattr(tasks, "attempts_left", lambda left=left: left)
        doc_id = make_document()
        with pytest.raises(storage.StorageError):
            tasks.process_document(str(doc_id))
    assert no_waiting == [2, 4, 8]


# ---- with a real RQ worker (fake Redis): the retry counter behaves as the code expects ----
fakeredis = pytest.importorskip("fakeredis")


def run_with_rq(doc_id, retries):
    redis = fakeredis.FakeStrictRedis()
    queue = Queue("ocr", connection=redis)
    queue.enqueue("ocr_worker.tasks.process_document", str(doc_id), retry=Retry(max=retries))

    class TestWorker(SimpleWorker):
        death_penalty_class = TimerDeathPenalty

    TestWorker([queue], connection=redis).work(burst=True)


def test_rq_retries_the_job_until_it_succeeds(make_document, get_document, fake_pipeline, monkeypatch):
    attempts = []

    def flaky_download(key):
        attempts.append(key)
        if len(attempts) < 3:
            raise storage.StorageError("minio down")
        return b"%PDF"

    monkeypatch.setattr(tasks.storage, "download_pdf", flaky_download)
    doc_id = make_document()
    run_with_rq(doc_id, retries=2)                    # 1 run + 2 retries
    assert len(attempts) == 3
    assert get_document(doc_id).status == "COMPLETED"


def test_rq_gives_up_after_the_last_retry(make_document, get_document, fake_pipeline, monkeypatch):
    attempts = []

    def broken_download(key):
        attempts.append(key)
        raise storage.StorageError("Could not download x from storage")

    monkeypatch.setattr(tasks.storage, "download_pdf", broken_download)
    doc_id = make_document()
    run_with_rq(doc_id, retries=2)
    assert len(attempts) == 3                         # 1 run + 2 retries, then FAILED
    doc = get_document(doc_id)
    assert doc.status == "FAILED"
    assert "Could not download" in doc.error_message