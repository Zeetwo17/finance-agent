# Financial Research Agent — backend image (FastAPI + uvicorn).
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first so source edits don't bust the dependency layer.
COPY pyproject.toml ./
RUN pip install --no-cache-dir .

# Application code.
COPY app/ ./app/
COPY eval/ ./eval/
COPY scripts/ ./scripts/
COPY migrations/ ./migrations/

EXPOSE 8000

# Shell form so ${PORT} expands at runtime (Render injects PORT).
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
