"""The last step before a file is stored: drop the metadata it came with."""
from __future__ import annotations

import os

from django.core.files.base import File

from . import transcode
from .images import PhotoError, clean_photo


class MediaError(Exception):
    """The file could not be prepared; the message is safe to show."""


def prepare_upload(file_obj: File, mime: str) -> File:
    """Return a copy without metadata. ``mime`` comes from detect_media_kind, not from the client."""
    name = os.path.basename(file_obj.name or "file")
    try:
        if mime.startswith("image/"):
            return clean_photo(file_obj, mime, name)
        return transcode.clean_video(file_obj, mime, name)
    except (PhotoError, transcode.TranscodeError) as exc:
        raise MediaError(str(exc)) from exc
