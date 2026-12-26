"""Hooks for django-axes, which counts failed sign-ins and locks them out for a while."""
from __future__ import annotations

from typing import Any

from .models import normalize_email_address


def login_name(request: Any, credentials: dict[str, Any] | None = None) -> str:
    """The email being tried, one spelling per mailbox. The admin form calls it `username`."""
    data = credentials or getattr(request, "POST", None) or {}
    return normalize_email_address(str(data.get("email") or data.get("username") or ""))
