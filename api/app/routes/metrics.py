from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.services import metrics_service

router = APIRouter(tags=["monitoring"])


@router.get("/metrics", response_class=PlainTextResponse)
def metrics(db: Session = Depends(get_db)):
    """Prometheus text format, computed from the database at each scrape."""
    body = metrics_service.render_prometheus(metrics_service.collect(db))
    return PlainTextResponse(body, media_type="text/plain; version=0.0.4; charset=utf-8")