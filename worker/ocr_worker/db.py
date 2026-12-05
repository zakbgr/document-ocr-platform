from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from ocr_worker.config import settings

PSYCOPG2_PREFIX = "postgresql+psycopg2://"
POSTGRES_PREFIX = "postgresql://"


# --- Helpers ---


def _normalize_database_url(raw_url: str) -> str:
    """Force the psycopg2 driver when given a plain postgresql:// URL."""
    if raw_url.startswith(POSTGRES_PREFIX):
        return raw_url.replace(POSTGRES_PREFIX, PSYCOPG2_PREFIX, 1)
    return raw_url


# --- Engine & Session ---


database_url = _normalize_database_url(settings.database_url)
engine = create_engine(database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


# --- Declarative Base ---


class Base(DeclarativeBase):
    """Base class for worker ORM models."""