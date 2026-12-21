# Build from backend/:  docker build -f services/ingestion-worker/Dockerfile --build-arg SERVICE=ingestion-worker .
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

ARG SERVICE=ingestion-worker
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

COPY . .
RUN uv sync --package ${SERVICE} --frozen --no-dev --no-editable

ENV PATH="/app/.venv/bin:$PATH"
# Tesseract reads scanned PDF pages (OCR). Without it, scanned files are retried and then dead-lettered.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --no-create-home appuser
USER 10001
WORKDIR /app/services/ingestion-worker
EXPOSE 8000
CMD ["uvicorn", "app.asgi:app", "--host", "0.0.0.0", "--port", "8000"]
