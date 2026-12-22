"""Read-only admin for consent records."""
from __future__ import annotations

from django.contrib import admin
from django.http import HttpRequest

from .models import ConsentRecord


@admin.register(ConsentRecord)
class ConsentRecordAdmin(admin.ModelAdmin):
    """Evidence log: viewable and searchable, never edited."""

    list_display = ["created_at", "consent_id", "action", "policy_version", "categories"]
    list_filter = ["action", "policy_version"]
    search_fields = ["consent_id"]
    readonly_fields = [f.name for f in ConsentRecord._meta.fields]

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Records come only from the website."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: ConsentRecord | None = None) -> bool:
        """Evidence must not change."""
        return False

    def has_delete_permission(self, request: HttpRequest, obj: ConsentRecord | None = None) -> bool:
        """Evidence must not be deleted from the admin."""
        return False
