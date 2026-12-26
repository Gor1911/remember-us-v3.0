"""Admin for memorial pages."""
from __future__ import annotations

from django import forms
from django.contrib import admin

from apps.audit.utils import log_action
from apps.media.forms import MediaFileForm
from apps.media.models import MediaFile

from .models import MemorialPage, MilitaryAward, PageState, TimelineEntry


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
    form = MediaFileForm
    extra = 1
    fields = ["file", "media_type", "is_primary_portrait", "caption", "order"]
    ordering = ["order"]


class MemorialPageForm(forms.ModelForm):
    """Publishing goes through the review on the site: it checks which version was seen."""

    class Meta:
        model = MemorialPage
        fields = "__all__"

    def clean_state(self) -> str:
        """Any state but a new ACTIVE."""
        state = self.cleaned_data["state"]
        if state == PageState.ACTIVE and "state" in self.changed_data:
            raise forms.ValidationError("Approve memorials in the moderation queue of the site.")
        return state


@admin.register(MemorialPage)
class MemorialPageAdmin(admin.ModelAdmin):
    form = MemorialPageForm
    list_display = ["full_name", "slug", "page_type", "state", "owner", "created_at"]
    list_filter = ["state", "page_type"]
    search_fields = ["first_name", "last_name", "slug"]
    readonly_fields = ["slug", "created_at", "updated_at", "approved_at", "approved_by", "memorial_url"]
    # A dropdown would list every media file of every memorial.
    raw_id_fields = ["animation_source"]
    inlines = [TimelineEntryInline, MilitaryAwardInline, MediaFileInline]

    def save_model(self, request, obj, form, change) -> None:
        """Write only the changed fields: a payment may have arrived since the form was opened."""
        if change:
            fields = [f for f in form.changed_data if f in form.fields]
            obj.save(update_fields=[*fields, "updated_at"])
        else:
            super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change) -> None:
        """Count the edit, so that a review of the older content can't approve it."""
        super().save_related(request, form, formsets, change)
        if change and (form.has_changed() or any(f.has_changed() for f in formsets)):
            MemorialPage.lock(pk=form.instance.pk).register_edit(by_admin=True)
            log_action(
                request.user, "page.update", form.instance,
                fields=sorted(form.changed_data), via="django-admin",
            )
