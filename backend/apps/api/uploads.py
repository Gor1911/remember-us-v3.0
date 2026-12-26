"""Shared by the views that store an upload."""
from __future__ import annotations

from django.core.files.base import File
from rest_framework.exceptions import ValidationError

from apps.media.prepare import MediaError, prepare_upload


def prepared_or_400(file_obj: File, mime: str) -> File:
    """The upload without its metadata. Call it before the transaction: it can take seconds."""
    try:
        return prepare_upload(file_obj, mime)
    except MediaError as exc:
        raise ValidationError({"file": str(exc)}) from exc
