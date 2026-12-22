"""Cookie-consent records: evidence that a choice was given (GDPR Art. 7(1))."""
from __future__ import annotations

from django.db import models

from apps.core.models import BaseModel


class ConsentAction(models.TextChoices):
    """How the visitor made the choice."""

    ACCEPT_ALL = "accept_all", "Accept all"
    REJECT_ALL = "reject_all", "Reject non-essential"
    CUSTOM = "custom", "Custom choice"
    WITHDRAW = "withdraw", "Withdrawal of a category"


class ConsentRecord(BaseModel):
    """One choice from one browser. Append-only and anonymous: no user, no IP address."""

    consent_id = models.UUIDField(db_index=True, help_text="Random id generated in the browser.")
    policy_version = models.CharField(max_length=32)
    action = models.CharField(max_length=20, choices=ConsentAction.choices)
    categories = models.JSONField(help_text="Category name → granted (bool). Necessary is always true.")
    user_agent = models.CharField(max_length=256, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        """Short label for the admin."""
        return f"{self.consent_id} · {self.action} · {self.policy_version}"
