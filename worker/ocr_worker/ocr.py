import logging

import pytesseract
from pdf2image import convert_from_bytes, pdfinfo_from_bytes
from pdf2image.exceptions import (
    PDFInfoNotInstalledError,
    PDFPageCountError,
    PDFSyntaxError,
)

from ocr_worker.config import settings

logger = logging.getLogger(__name__)

BATCH_PAGES = 5  # pages rendered at a time, to keep memory usage low

if settings.tesseract_cmd:
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd


class OcrError(Exception):
    """A problem with the document or the OCR tools."""


def _poppler() -> dict:
    return {"poppler_path": settings.poppler_path} if settings.poppler_path else {}


def count_pages(pdf_bytes: bytes) -> int:
    try:
        return int(pdfinfo_from_bytes(pdf_bytes, **_poppler())["Pages"])
    except PDFInfoNotInstalledError as exc:
        raise OcrError("Poppler is not installed on the worker") from exc
    except (PDFPageCountError, PDFSyntaxError, KeyError, ValueError) as exc:
        raise OcrError("The PDF cannot be read (corrupt or protected file)") from exc


def pdf_to_text(pdf_bytes: bytes) -> str:
    """Render the PDF pages to images and read them with Tesseract."""
    pages = count_pages(pdf_bytes)

    if pages < 1:
        raise OcrError("The PDF has no pages")
    if pages > settings.max_pages:
        raise OcrError(f"The PDF has {pages} pages, the limit is {settings.max_pages}")

    texts = []

    for first in range(1, pages + 1, BATCH_PAGES):
        last = min(first + BATCH_PAGES - 1, pages)

        try:
            images = convert_from_bytes(
                pdf_bytes,
                dpi=settings.ocr_dpi,
                first_page=first,
                last_page=last,
                **_poppler(),
            )
        except (PDFPageCountError, PDFSyntaxError) as exc:
            raise OcrError("The PDF cannot be rendered") from exc

        for image in images:
            try:
                texts.append(
                    pytesseract.image_to_string(image, lang=settings.ocr_language)
                )
            except pytesseract.TesseractNotFoundError as exc:
                raise OcrError("Tesseract is not installed on the worker") from exc
            except pytesseract.TesseractError as exc:
                raise OcrError("Tesseract failed to read a page") from exc
            finally:
                image.close()

        logger.info("OCR done for pages %s-%s of %s", first, last, pages)

    text = "\n\n".join(part.strip() for part in texts).strip()
    return text.replace("\x00", "")  # PostgreSQL TEXT cannot store NUL characters
