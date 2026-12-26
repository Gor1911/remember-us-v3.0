FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    gunicorn==21.2.0 \
    psycopg2-binary==2.9.9

COPY . .

RUN mkdir -p staticfiles mediafiles

# Everything in this image (gunicorn, the Celery worker, manage.py) runs as an unprivileged user.
# The media/static volumes must belong to it: infra/deploy.sh chowns them to 10001 on every deploy.
RUN useradd --uid 10001 --user-group --create-home --shell /usr/sbin/nologin app \
    && chown -R app:app /app/staticfiles /app/mediafiles
USER app

ENV DJANGO_SETTINGS_MODULE=config.settings.staging
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--worker-class", "gthread", \
     "--workers", "2", \
     "--threads", "8", \
     "--timeout", "120", \
     "--access-logfile", "-"]
