FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml /app/
COPY app /app/app
COPY scripts /app/scripts
COPY alembic.ini /app/alembic.ini
COPY alembic /app/backend/alembic
ARG BACKEND_EXTRAS=local-ml
RUN pip install --no-cache-dir -e ".[${BACKEND_EXTRAS}]"

RUN useradd -m appuser && mkdir -p /home/appuser/.cache/huggingface && chown -R appuser:appuser /app /home/appuser/.cache
USER appuser

EXPOSE 8080

# Worker command:
# python -m app.workers.worker_main
# Migration command:
# python scripts/run_migrations.py
CMD ["sh","-c","uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
