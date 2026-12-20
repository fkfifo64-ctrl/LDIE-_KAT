# ILDE Orchestrator Dockerfile
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl ca-certificates && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY services/__init__.py ./services/__init__.py
COPY services/orchestrator ./services/orchestrator
COPY services/discovery ./services/discovery
COPY services/fingerprinting ./services/fingerprinting
COPY services/connectors ./services/connectors
COPY services/extraction ./services/extraction
COPY services/processing ./services/processing
COPY services/crawler ./services/crawler
COPY config ./config
COPY policies ./policies

EXPOSE 8000

CMD ["python", "-m", "services.orchestrator.main"]
