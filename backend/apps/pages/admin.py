"""Admin for memorial pages."""
from __future__ import annotations

from django.contrib import admin

from apps.audit.utils import log_action
from apps.media.models import MediaFile
from apps.notifications.services import queue_email

from .models import MemorialPage, MilitaryAward, TimelineEntry


class TimelineEntryInline(admin.TabularInline):
    model = TimelineEntry
    extra = 0
    ordering = ["year", "order"]


class MilitaryAwardInline(admin.TabularInline):
    model = MilitaryAward
    extra = 0
    ordering = ["order"]


class MediaFileInline(admin.TabularInline):
    model = MediaFile
    extra = 1
    fields = ["file", "media_type", "is_primary_portrait", "caption", "order"]
    ordering = ["order"]


@admin.register(MemorialPage)
class MemorialPageAdmin(admin.ModelAdmin):
    list_display = ["full_name", "slug", "page_type", "state", "owner", "created_at"]
    list_filter = ["state", "page_type"]
    search_fields = ["first_name", "last_name", "slug"]
    readonly_fields = ["slug", "created_at", "updated_at", "approved_at", "memorial_url"]
    # A dropdown would list every media file of every memorial.
    raw_id_fields = ["animation_source"]
    inlines = [TimelineEntryInline, MilitaryAwardInline, MediaFileInline]

    actions = ["approve_pages"]

    @admin.action(description="Approve selected pages")
    def approve_pages(self, request, queryset):
        """Bulk approve pages from admin panel."""
        for page in queryset.filter(state="moderation"):
            first_approval = not page.has_published_version
            page.approve(request.user)
            log_action(request.user, "page.approve", page, via="django-admin")
            queue_email("page_approved" if first_approval else "edit_approved", page.pk)
        self.message_user(request, "Selected pages approved.")
