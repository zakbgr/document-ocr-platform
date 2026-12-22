import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class DocumentTextOut(BaseModel):
    id: uuid.UUID
    filename: str
    text: str