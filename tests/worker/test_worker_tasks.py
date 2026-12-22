import uuid
from ocr_worker import storage, ocr, tasks
from ocr_worker.models import DocumentStatus


def test_queued_document_is_completed(make_document, get_document, fake_pipeline):
    doc_id = make_document()
    tasks.process_document(str(doc_id))
    doc = get_document(doc_id)
    assert doc.status == "COMPLETED"
    assert doc.extracted_text == "recognized text"
    assert doc.processing_started_at is not None
    assert doc.processing_finished_at is not None
    assert doc.error_message is None
    assert fake_pipeline.downloads == [f"{doc_id}/original.pdf"]  # key rebuilt from the id


def test_duplicate_job_is_skipped(make_document, get_document, fake_pipeline):
    doc_id = make_document()
    tasks.process_document(str(doc_id))
    # same job delivered twice
    tasks.process_document(str(doc_id))
    assert get_document(doc_id).status == "COMPLETED"
    assert len(fake_pipeline.downloads) == 1  # OCR ran only once


def test_completed_document_is_not_changed(make_document, get_document, fake_pipeline):
    doc_id = make_document(DocumentStatus.COMPLETED, text="old text")
    tasks.process_document(str(doc_id))
    doc = get_document(doc_id)
    assert doc.status == "COMPLETED"
    assert doc.extracted_text == "old text"
    assert fake_pipeline.downloads == []


def test_document_that_is_not_queued_is_skipped(make_document, get_document, fake_pipeline):
    doc_id = make_document(DocumentStatus.UPLOADED)
    tasks.process_document(str(doc_id))
    assert get_document(doc_id).status == "UPLOADED"
    assert fake_pipeline.downloads == []


def test_unknown_document_does_not_crash(session_factory, fake_pipeline):
    tasks.process_document(str(uuid.uuid4()))


def test_unreadable_pdf_marks_document_failed(make_document, get_document, fake_pipeline):
    fake_pipeline.ocr_error = ocr.OcrError("The PDF cannot be read (corrupt or protected file)")
    doc_id = make_document()
    tasks.process_document(str(doc_id))
    doc = get_document(doc_id)
    assert doc.status == "FAILED"
    assert "cannot be read" in doc.error_message
    assert doc.extracted_text is None
    assert doc.processing_finished_at is not None


def test_storage_error_marks_document_failed(make_document, get_document, fake_pipeline):
    fake_pipeline.download_error = storage.StorageError("Could not download x from storage")
    doc_id = make_document()
    tasks.process_document(str(doc_id))
    doc = get_document(doc_id)
    assert doc.status == "FAILED"
    assert "Could not download" in doc.error_message