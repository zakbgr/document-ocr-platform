import os
import uuid


class UploadValidationError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def build_object_key(doc_id: uuid.UUID) -> str:
    return f"{doc_id}/original.pdf"


def validate_pdf(filename: str | None, content: bytes, max_bytes: int) -> str:
    """Validate an upload and return a cleaned filename."""
    if not filename or not filename.lower().endswith(".pdf"):
        raise UploadValidationError(415, "Only .pdf files are accepted")
    if len(content) == 0:
        raise UploadValidationError(400, "The file is empty")
    if len(content) > max_bytes:
        raise UploadValidationError(413, "The file is too large")
    if not content.startswith(b"%PDF-"):
        raise UploadValidationError(415, "The file is not a valid PDF")
    return os.path.basename(filename.replace("\\", "/"))[:255]