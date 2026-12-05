from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import Base, engine
from app.logging_config import setup_logging
from app.routes import documents, metrics

setup_logging(settings.log_level)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.db_auto_create:  # local development only
        Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Document OCR API", version=settings.app_version, lifespan=lifespan)
app.include_router(documents.router)
app.include_router(metrics.router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "version": settings.app_version}


@app.get("/", include_in_schema=False)
def web_page():
    """The simple web page: upload a PDF, follow its status, read the text."""
    return FileResponse(STATIC_DIR / "index.html")