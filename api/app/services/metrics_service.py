from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentStatus, utcnow

PENDING = (DocumentStatus.UPLOADED.value, DocumentStatus.QUEUED.value)
LAST_COMPLETED = 200  # processing times are computed on the latest completed documents


@dataclass
class Metrics:
    per_status: dict = field(default_factory=dict)
    pending: int = 0
    processing_avg_seconds: float = 0.0
    processing_max_seconds: float = 0.0
    oldest_pending_age_seconds: float = 0.0


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def collect(db: Session, now: datetime | None = None) -> Metrics:
    now = now or utcnow()
    counts = dict(db.execute(select(Document.status, func.count()).group_by(Document.status)).all())
    per_status = {s.value: counts.get(s.value, 0) for s in DocumentStatus}

    rows = db.execute(
        select(Document.processing_started_at, Document.processing_finished_at)
        .where(
            Document.status == DocumentStatus.COMPLETED.value,
            Document.processing_started_at.is_not(None),
            Document.processing_finished_at.is_not(None),
        )
        .order_by(Document.processing_finished_at.desc())
        .limit(LAST_COMPLETED)
    ).all()
    durations = [(_aware(end) - _aware(start)).total_seconds() for start, end in rows]

    oldest = db.scalar(select(func.min(Document.created_at)).where(Document.status.in_(PENDING)))

    return Metrics(
        per_status=per_status,
        pending=sum(per_status[s] for s in PENDING),
        processing_avg_seconds=sum(durations) / len(durations) if durations else 0.0,
        processing_max_seconds=max(durations) if durations else 0.0,
        oldest_pending_age_seconds=max((now - _aware(oldest)).total_seconds(), 0.0) if oldest else 0.0,
    )


def render_prometheus(m: Metrics) -> str:
    lines = [
        "# HELP ocr_documents_pending Documents waiting to be processed (UPLOADED or QUEUED).",
        "# TYPE ocr_documents_pending gauge",
        f"ocr_documents_pending {m.pending}",
        "# HELP ocr_documents Documents per status.",
        "# TYPE ocr_documents gauge",
    ]
    lines += [f'ocr_documents{{status="{status}"}} {count}' for status, count in m.per_status.items()]
    lines += [
        "# HELP ocr_processing_seconds_avg Average OCR time of the latest completed documents.",
        "# TYPE ocr_processing_seconds_avg gauge",
        f"ocr_processing_seconds_avg {m.processing_avg_seconds:.3f}",
        "# HELP ocr_processing_seconds_max Longest OCR time of the latest completed documents.",
        "# TYPE ocr_processing_seconds_max gauge",
        f"ocr_processing_seconds_max {m.processing_max_seconds:.3f}",
        "# HELP ocr_oldest_pending_age_seconds Age of the oldest pending document.",
        "# TYPE ocr_oldest_pending_age_seconds gauge",
        f"ocr_oldest_pending_age_seconds {m.oldest_pending_age_seconds:.1f}",
    ]
    return "\n".join(lines) + "\n"