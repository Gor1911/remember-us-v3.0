"""Celery task that sends one transactional email."""
from __future__ import annotations

import logging

from celery import shared_task

from .emails import BUILDERS

logger = logging.getLogger(__name__)


@shared_task(
    ignore_result=True,
    autoretry_for=(OSError,),  # includes smtplib.SMTPException and connection errors
    max_retries=5,
    retry_backoff=60,  # 1, 2, 4, 8, 16 minutes
    retry_backoff_max=1800,
    retry_jitter=False,
)
def send_email(kind: str, object_id: str) -> None:
    """Build the email from current data and send it. Mail server errors are retried."""
    email = BUILDERS[kind](object_id)
    if email is None:
        logger.info("Email %s for %s skipped: no longer relevant", kind, object_id)
        return
    email.message().send()
