# Build from the backend/ folder, passing the service name:
#   docker build -f services/document-service/Dockerfile --build-arg SERVICE=document-service .
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

ARG SERVICE
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1
WORKDIR /app

# Only this service and the shared library are installed, from the lockfile.
COPY . .
RUN uv sync --package ${SERVICE} --frozen --no-dev --no-editable

ENV PATH="/app/.venv/bin:$PATH"
RUN useradd --uid 10001 --no-create-home appuser
USER 10001
EXPOSE 8000
# The service code lives under services/document-service; run from there so "app" imports resolve.
WORKDIR /app/services/document-service
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
