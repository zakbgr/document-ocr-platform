import uuid
from datetime import datetime, timedelta, timezone

from app.models import Document
from app.services import metrics_service

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def add(session_factory, status, created_minutes_ago=0, started=None, finished=None):
    doc_id = uuid.uuid4()
    with session_factory() as db:
        db.add(
            Document(
                id=doc_id,
                filename="a.pdf",
                object_key=f"{doc_id}/original.pdf",
                status=status,
                created_at=NOW - timedelta(minutes=created_minutes_ago),
                processing_started_at=started,
                processing_finished_at=finished,
            )
        )
        db.commit()


def test_empty_database_gives_zeros(session_factory):
    with session_factory() as db:
        m = metrics_service.collect(db, now=NOW)
    assert m.pending == 0
    assert m.per_status == {s: 0 for s in ["UPLOADED", "QUEUED", "PROCESSING", "COMPLETED", "FAILED"]}
    assert m.processing_avg_seconds == 0 and m.oldest_pending_age_seconds == 0


def test_counts_pending_and_processing_times(session_factory):
    add(session_factory, "UPLOADED", created_minutes_ago=5)
    add(session_factory, "QUEUED", created_minutes_ago=30)
    add(session_factory, "FAILED")
    start = NOW - timedelta(hours=1)
    add(session_factory, "COMPLETED", started=start, finished=start + timedelta(seconds=10))
    add(session_factory, "COMPLETED", started=start, finished=start + timedelta(seconds=20))
    with session_factory() as db:
        m = metrics_service.collect(db, now=NOW)
    assert m.pending == 2
    assert m.per_status["COMPLETED"] == 2 and m.per_status["FAILED"] == 1
    assert m.processing_avg_seconds == 15 and m.processing_max_seconds == 20
    assert m.oldest_pending_age_seconds == 30 * 60


def test_metrics_endpoint_uses_the_prometheus_text_format(client, update_document):
    doc = client.post("/documents", files={"file": ("a.pdf", b"%PDF-1.4 x", "application/pdf")}).json()
    r = client.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert "ocr_documents_pending 1" in r.text
    assert 'ocr_documents{status="QUEUED"} 1' in r.text
    update_document(doc["id"], status="COMPLETED")
    assert "ocr_documents_pending 0" in client.get("/metrics").text