import uuid

from ocr_worker import tasks
from ocr_worker.models import DocumentStatus


def test_queued_document_is_completed(make_document, get_document):
    doc_id = make_document()
    tasks.process_document(str(doc_id))
    doc = get_document(doc_id)
    assert doc.status == "COMPLETED"
    assert "invoice.pdf" in doc.extracted_text
    assert doc.processing_started_at is not None
    assert doc.processing_finished_at is not None
    assert doc.error_message is None


def test_duplicate_job_is_skipped(make_document, get_document):
    doc_id = make_document()
    tasks.process_document(str(doc_id))
    first_text = get_document(doc_id).extracted_text
    tasks.process_document(str(doc_id))          # same job delivered twice
    doc = get_document(doc_id)
    assert doc.status == "COMPLETED"
    assert doc.extracted_text == first_text


def test_completed_document_is_not_changed(make_document, get_document):
    doc_id = make_document(DocumentStatus.COMPLETED, text="old text")
    tasks.process_document(str(doc_id))
    doc = get_document(doc_id)
    assert doc.status == "COMPLETED"
    assert doc.extracted_text == "old text"


def test_document_that_is_not_queued_is_skipped(make_document, get_document):
    doc_id = make_document(DocumentStatus.UPLOADED)
    tasks.process_document(str(doc_id))
    assert get_document(doc_id).status == "UPLOADED"


def test_unknown_document_does_not_crash(session_factory):
    tasks.process_document(str(uuid.uuid4()))


def test_failure_marks_document_failed(make_document, get_document, monkeypatch):
    def boom(db, doc_id):
        raise RuntimeError("ocr exploded")

    monkeypatch.setattr(tasks, "run_ocr", boom)
    doc_id = make_document()
    tasks.process_document(str(doc_id))
    doc = get_document(doc_id)
    assert doc.status == "FAILED"
    assert "ocr exploded" in doc.error_message
    assert doc.processing_finished_at is not None