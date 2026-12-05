from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.db import Base, engine
from app.logging_config import setup_logging
from app.routes import documents, metrics

setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.db_auto_create:  # local development only
        Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Document OCR API", version=settings.app_version, lifespan=lifespan)
app.include_router(documents.router)
app.include_router(metrics.router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "version": settings.app_version}