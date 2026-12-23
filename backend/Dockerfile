FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    gunicorn==21.2.0 \
    psycopg2-binary==2.9.9

COPY . .

RUN mkdir -p staticfiles mediafiles

# Unprivileged user for processes that don't need root (the Celery worker, see infra/docker-compose.yml).
# gunicorn still runs as root because it writes uploads to the media volume, whose files root owns.
RUN useradd --uid 10001 --user-group --create-home --shell /usr/sbin/nologin app

ENV DJANGO_SETTINGS_MODULE=config.settings.staging
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "3", \
     "--timeout", "120", \
     "--access-logfile", "-"]
