FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    DATABASE_PATH=/tmp/disasterx/agritwin.db \
    DISASTER_MEDIA_DIR=/tmp/disasterx/media
WORKDIR /app

COPY deep-learning/requirements.txt /app/requirements-base.txt
COPY deep-learning/requirements-disaster.txt /app/requirements-disaster.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r /app/requirements-base.txt -r /app/requirements-disaster.txt \
    && mkdir -p /tmp/disasterx/media

COPY deep-learning/ /app/deep-learning/
COPY frontend/ /app/frontend/
COPY documentation/ /app/documentation/
WORKDIR /app/deep-learning
EXPOSE 8080
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
