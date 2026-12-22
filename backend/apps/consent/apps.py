"""Consent app config."""
from __future__ import annotations

from django.apps import AppConfig


class ConsentConfig(AppConfig):
    """Anonymous log of cookie-consent choices made on the website."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.consent"
