"""Development settings."""
from __future__ import annotations

from pathlib import Path

from .base import *  # noqa: F401, F403

DEBUG = True

# SQLite for local development — no Postgres required
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": Path(__file__).resolve().parent.parent.parent / "db.sqlite3",
    }
}

# Show all SQL in dev
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler"},
    },
    "loggers": {
        "django.db.backends": {
            "handlers": ["console"],
            "level": "DEBUG",
        },
    },
}

# In-process cache so throttling works without Redis in dev/tests
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# No authenticator app needed on a developer's machine
ADMIN_OTP_REQUIRED = env.bool("ADMIN_OTP_REQUIRED", default=False)  # noqa: F405

# Allow all origins in dev
CORS_ALLOW_ALL_ORIGINS = True

# Print emails to the console unless EMAIL_BACKEND is set explicitly
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")  # noqa: F405

# Run Celery tasks in-process: dev and tests need neither Redis nor a worker
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=True)  # noqa: F405
