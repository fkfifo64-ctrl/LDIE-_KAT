# ILDE Orchestrator Dockerfile
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

# зависимости النظام
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl && \
    rm -rf /var/lib/apt/lists/*

# تحميل dependencis أولاً للاستفادة من ك cache Docker
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# نسخ الكود والإعدادات والسياسات
COPY services/orchestrator ./services/orchestrator
COPY config ./config
COPY policies ./policies

EXPOSE 8000

CMD ["python", "services/orchestrator/main.py"]
