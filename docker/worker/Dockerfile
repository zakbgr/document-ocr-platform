FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Tesseract (OCR) et Poppler (PDF -> images, utilise par pdf2image)
# tesseract-ocr installe deja la langue anglaise (eng)
RUN apt-get update \
        && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY run_worker.py .
COPY ocr_worker ./ocr_worker

RUN useradd --create-home --uid 1000 appuser
USER appuser

CMD ["python", "run_worker.py"]