"""Client address behind the reverse proxy."""
from __future__ import annotations

from typing import Any

from django.conf import settings


def client_ip(request: Any) -> str | None:
    """Return the client IP.

    X-Forwarded-For is honoured only when settings.TRUST_X_FORWARDED_FOR is on
    (nginx appends the real peer, so the rightmost entry is the trustworthy one).
    """
    if getattr(settings, "TRUST_X_FORWARDED_FOR", False):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR")
