from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from ocr_worker.config import settings

url = settings.database_url
if url.startswith("postgresql://"):
    # Force the psycopg2 driver (SQLAlchemy may default to psycopg v3)
    url = url.replace("postgresql://", "postgresql+psycopg2://", 1)


def make_engine(**kwargs):
    return create_engine(url, pool_pre_ping=True, **kwargs)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass