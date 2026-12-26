from __future__ import annotations

from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """Transactional emails, sent by the Celery worker."""

    name = "apps.notifications"
