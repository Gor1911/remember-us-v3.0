"""Email backend for a server without a mail service."""
from __future__ import annotations

import logging
from collections.abc import Sequence

from django.core.mail import EmailMessage
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)


class LogSubjectBackend(BaseEmailBackend):
    """Logs that an email was not sent. Never its text: a reset link in a log is a way in."""

    def send_messages(self, email_messages: Sequence[EmailMessage]) -> int:
        """Log the subjects only."""
        for message in email_messages:
            logger.warning("Email not sent, no mail service configured: %s", message.subject)
        return len(email_messages)
