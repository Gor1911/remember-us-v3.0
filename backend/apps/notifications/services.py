"""Entry point for the rest of the code: queue an email and never break the caller."""
from __future__ import annotations

import logging
from typing import Any

from .tasks import send_email

logger = logging.getLogger(__name__)


def queue_email(kind: str, object_id: Any) -> None:
    """Queue an email. Call it after the related transaction has been committed.

    A broken broker is logged and swallowed: the request itself has already succeeded.
    """
    try:
        send_email.delay(kind, str(object_id))
    except Exception:  # noqa: BLE001
        logger.exception("Email %s for %s could not be queued", kind, object_id)
