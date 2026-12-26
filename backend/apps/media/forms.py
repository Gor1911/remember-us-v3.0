"""Django admin form for media: the same checks as in the API."""
from __future__ import annotations

from typing import Any

from django import forms
from django.conf import settings

from .models import MediaFile, MediaType
from .prepare import MediaError, prepare_upload
from .validators import detect_media_kind

_TYPES = {
    "image": (MediaType.PORTRAIT, MediaType.PHOTO, MediaType.ANIMATION_SOURCE),
    "video": (MediaType.VIDEO, MediaType.LIVING_PORTRAIT),
}


class MediaFileForm(forms.ModelForm):
    """Detects the real type of a new file and stores it without metadata."""

    class Meta:
        model = MediaFile
        fields = "__all__"

    def clean(self) -> dict[str, Any]:
        """Runs only for a newly chosen file; other fields of old rows stay editable."""
        cleaned = super().clean() or self.cleaned_data
        upload = cleaned.get("file")
        if not upload or "file" not in self.changed_data:
            return cleaned
        detected = detect_media_kind(upload)
        if detected is None:
            self.add_error("file", "Allowed: JPEG, PNG, WebP photos; MP4, WebM videos.")
            return cleaned
        kind, mime = detected
        limit = settings.MAX_IMAGE_UPLOAD_BYTES if kind == "image" else settings.MAX_VIDEO_UPLOAD_BYTES
        if upload.size > limit:
            self.add_error("file", f"File too large. Maximum is {limit // (1024 * 1024)} MB.")
            return cleaned
        if cleaned.get("media_type") not in _TYPES[kind]:
            self.add_error("media_type", f"This type does not fit: the file is a {kind}.")
            return cleaned
        try:
            cleaned["file"] = prepare_upload(upload, mime)
        except MediaError as exc:
            self.add_error("file", str(exc))
            return cleaned
        self.instance.mime_type = mime
        self.instance.file_size = cleaned["file"].size
        self.instance.original_filename = (upload.name or "")[:255]
        return cleaned
