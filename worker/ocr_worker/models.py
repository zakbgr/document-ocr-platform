import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ocr_worker.db import Base

FILENAME_MAX_LEN = 255
OBJECT_KEY_MAX_LEN = 512
STATUS_MAX_LEN = 20


# --- Time & Status ---


def utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class DocumentStatus(str, enum.Enum):
    """Lifecycle states for a document in the OCR pipeline."""

    UPLOADED = "UPLOADED"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


# --- ORM Model ---


# Same table as the API model (the database is shared, the code is not).
class Document(Base):
    """ORM representation of the shared documents table."""

    __tablename__ = "documents"

    # Identity & file metadata
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    filename: Mapped[str] = mapped_column(String(FILENAME_MAX_LEN))
    object_key: Mapped[str] = mapped_column(String(OBJECT_KEY_MAX_LEN))

    # Processing state & results
    status: Mapped[str] = mapped_column(
        String(STATUS_MAX_LEN),
        default=DocumentStatus.UPLOADED.value,
        index=True,
    )
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Record & processing timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    processing_finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )