FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    INNOVEDAM_DATA_DIR=/app/data \
    INNOVEDAM_ENABLE_ML_SECOND_OPINION=1 \
    INNOVEDAM_MAX_UPLOAD_MB=25 \
    INNOVEDAM_REQUEST_TIMEOUT_SEC=60 \
    INNOVEDAM_LOG_LEVEL=INFO

WORKDIR /app/backend

RUN pip install --no-cache-dir uv==0.6.14

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/ ./
RUN mkdir -p /app/data

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

CMD [".venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
