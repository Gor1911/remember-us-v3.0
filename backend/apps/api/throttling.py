"""Rate limits beyond the DRF defaults."""
from __future__ import annotations

import hashlib

from django.conf import settings
from django.core.cache import cache
from rest_framework.permissions import SAFE_METHODS
from rest_framework.request import Request
from rest_framework.throttling import UserRateThrottle


class WriteRateThrottle(UserRateThrottle):
    """Changes made by one signed-in user; reading has its own, higher limit."""

    scope = "write"

    def get_cache_key(self, request: Request, view: object) -> str | None:
        """Count only authenticated, unsafe requests."""
        if request.method in SAFE_METHODS or not request.user.is_authenticated:
            return None
        return super().get_cache_key(request, view)


def allow_reset_email(email: str) -> bool:
    """False once an address has received its hourly share of reset emails."""
    digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    key = f"reset-email:{digest}"
    cache.add(key, 0, timeout=3600)
    try:
        return cache.incr(key) <= settings.RESET_EMAILS_PER_HOUR
    except ValueError:  # the counter expired between the two calls
        return True
