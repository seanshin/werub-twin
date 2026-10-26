FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# 시스템 의존성 (psycopg, 빌드 최소)
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY twin ./twin
COPY alembic.ini .
COPY alembic ./alembic

# 비루트 실행
RUN useradd -m appuser && chown -R appuser /app
USER appuser

EXPOSE 8200

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -fsS http://localhost:8200/health || exit 1

CMD ["uvicorn", "twin.main:app", "--host", "0.0.0.0", "--port", "8200"]
