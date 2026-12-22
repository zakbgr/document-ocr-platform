import uuid
from datetime import datetime, timedelta, timezone

from ocr_worker import recovery
from ocr_worker.config import settings
from ocr_worker.models import Document

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


class FakeQueue:
    def __init__(self, fail=False):
        self.jobs = []
        self.fail = fail

    def enqueue(self, func, doc_id, **kwargs):
        if self.fail:
            raise ConnectionError("redis down")
        self.jobs.append(doc_id)


def add(session_factory, status, started_ago=None, updated_ago=0):
    doc_id = uuid.uuid4()
    with session_factory() as db:
        db.add(
            Document(
                id=doc_id,
                filename="a.pdf",
                object_key=f"{doc_id}/original.pdf",
                status=status,
                processing_started_at=NOW - timedelta(seconds=started_ago) if started_ago else None,
                updated_at=NOW - timedelta(seconds=updated_ago),
            )
        )
        db.commit()
    return doc_id


def sweep(session_factory, queue):
    with session_factory() as db:
        return recovery.recover_stale_documents(db, queue, now=NOW)


def test_stale_processing_document_is_queued_again(session_factory, get_document):
    doc_id = add(session_factory, "PROCESSING", started_ago=settings.stale_processing_seconds + 60)
    queue = FakeQueue()
    assert sweep(session_factory, queue)["reclaimed"] == 1
    assert queue.jobs == [str(doc_id)]
    doc = get_document(doc_id)
    assert doc.status == "QUEUED" and doc.processing_started_at is None


def test_recent_processing_document_is_left_alone(session_factory, get_document):
    doc_id = add(session_factory, "PROCESSING", started_ago=30)
    queue = FakeQueue()
    assert sweep(session_factory, queue) == {"reclaimed": 0, "requeued": 0,"abandoned": 0, "errors": 0}
    assert queue.jobs == [] and get_document(doc_id).status == "PROCESSING"


def test_old_queued_document_is_sent_again_only_once(session_factory):
    doc_id = add(session_factory, "QUEUED", updated_ago=settings.requeue_after_seconds + 60)
    queue = FakeQueue()
    assert sweep(session_factory, queue)["requeued"] == 1
    assert sweep(session_factory, queue)["requeued"] == 0     # updated_at was refreshed
    assert queue.jobs == [str(doc_id)]


def test_recent_queued_document_is_left_alone(session_factory):
    add(session_factory, "QUEUED", updated_ago=10)
    queue = FakeQueue()
    assert sweep(session_factory, queue)["requeued"] == 0 and queue.jobs == []


def test_final_documents_are_never_touched(session_factory):
    add(session_factory, "COMPLETED", updated_ago=100000)
    add(session_factory, "FAILED", updated_ago=100000)
    queue = FakeQueue()
    assert sweep(session_factory, queue) == {"reclaimed": 0, "requeued": 0, "abandoned": 0, "errors": 0}


def test_old_upload_that_was_never_queued_is_marked_failed(session_factory, get_document):
    doc_id = add(session_factory, "UPLOADED", updated_ago=settings.abandoned_after_seconds + 60)
    queue = FakeQueue()
    assert sweep(session_factory, queue)["abandoned"] == 1
    assert queue.jobs == []                                   # nobody asked for this document
    doc = get_document(doc_id)
    assert doc.status == "FAILED" and "never queued" in doc.error_message
    assert sweep(session_factory, queue)["abandoned"] == 0    # final: not touched again


def test_recent_upload_is_left_alone(session_factory, get_document):
    doc_id = add(session_factory, "UPLOADED", updated_ago=60)  # the API may be about to queue it
    assert sweep(session_factory, FakeQueue())["abandoned"] == 0
    assert get_document(doc_id).status == "UPLOADED"

def test_redis_down_does_not_crash_the_check(session_factory, get_document):
    doc_id = add(session_factory, "PROCESSING", started_ago=settings.stale_processing_seconds + 60)
    result = sweep(session_factory, FakeQueue(fail=True))
    assert result["errors"] == 1 and result["reclaimed"] == 0
    assert get_document(doc_id).status == "QUEUED"            # will be sent again by the next checks