import io
import shutil
import pytest
from PIL import Image, ImageDraw, ImageFont
from ocr_worker import ocr
from ocr_worker.config import settings


class FakeImage:
    def __init__(self, label):
        self.label = label
        self.closed = False

    def close(self):
        self.closed = True


def patch_pages(monkeypatch, pages):
    """Pretend that the PDF has `pages` pages and that Tesseract reads 'page N'."""
    rendered = []

    def fake_info(pdf_bytes, **kwargs):
        return {"Pages": pages}

    def fake_convert(pdf_bytes, dpi, first_page, last_page, **kwargs):
        images = [FakeImage(f"page {n}") for n in range(first_page, last_page + 1)]
        rendered.extend(images)
        return images

    monkeypatch.setattr(ocr, "pdfinfo_from_bytes", fake_info)
    monkeypatch.setattr(ocr, "convert_from_bytes", fake_convert)
    monkeypatch.setattr(ocr.pytesseract, "image_to_string", lambda image, lang: f"  {image.label}  \n")
    return rendered


def test_pages_are_read_in_order_and_joined(monkeypatch):
    rendered = patch_pages(monkeypatch, pages=7)  # 7 pages -> 2 batches of 5 and 2
    text = ocr.pdf_to_text(b"%PDF")
    assert text == "\n\n".join(f"page {n}" for n in range(1, 8))
    assert all(image.closed for image in rendered)


def test_page_limit_is_enforced(monkeypatch):
    patch_pages(monkeypatch, pages=3)
    monkeypatch.setattr(settings, "max_pages", 2)
    with pytest.raises(ocr.OcrError, match="limit is 2"):
        ocr.pdf_to_text(b"%PDF")


def test_nul_characters_are_removed(monkeypatch):
    patch_pages(monkeypatch, pages=1)
    monkeypatch.setattr(ocr.pytesseract, "image_to_string", lambda image, lang: "a\x00b")
    assert ocr.pdf_to_text(b"%PDF") == "ab"


def test_tesseract_missing_gives_a_clear_error(monkeypatch):
    patch_pages(monkeypatch, pages=1)

    def missing(image, lang):
        raise ocr.pytesseract.TesseractNotFoundError()

    monkeypatch.setattr(ocr.pytesseract, "image_to_string", missing)
    with pytest.raises(ocr.OcrError, match="Tesseract is not installed"):
        ocr.pdf_to_text(b"%PDF")


# ---- tests with the real tools: skipped when Tesseract or Poppler are not installed

have_tools = bool(shutil.which("tesseract") or settings.tesseract_cmd) and bool(
    shutil.which("pdftoppm") or settings.poppler_path
)
real = pytest.mark.skipif(not have_tools, reason="Tesseract and Poppler are not installed")


def make_pdf(text):
    image = Image.new("RGB", (1000, 300), "white")
    try:
        font = ImageFont.load_default(size=60)
    except TypeError:
        pytest.skip("this Pillow version cannot draw a sized font")
    ImageDraw.Draw(image).text((40, 100), text, fill="black", font=font)
    buffer = io.BytesIO()
    image.save(buffer, format="PDF", resolution=200.0)
    return buffer.getvalue()


@real
def test_real_pdf_is_read_by_tesseract():
    text = ocr.pdf_to_text(make_pdf("HELLO WORLD 2026"))
    assert "HELLO" in text.upper()
    assert "WORLD" in text.upper()


@real
def test_corrupt_pdf_gives_a_clear_error():
    with pytest.raises(ocr.OcrError, match="cannot be read"):
        ocr.pdf_to_text(b"this is not a pdf")