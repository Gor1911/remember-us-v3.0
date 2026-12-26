"""Photos are stored without EXIF, XMP and comments: phones write the place of shooting there."""
from __future__ import annotations

import io
import threading
from typing import IO

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

from .validators import IMAGE_FORMATS

_FORMAT_BY_MIME = {mime: fmt for fmt, (mime, _) in IMAGE_FORMATS.items()}
_SAVE_OPTIONS: dict[str, dict] = {
    "JPEG": {"quality": 92, "optimize": True},
    "PNG": {"optimize": False},
    "WEBP": {"quality": 92},
}
# A decoded photo takes a few hundred megabytes: one at a time per process.
_one_at_a_time = threading.Lock()


class PhotoError(Exception):
    """The photo could not be processed; the message is safe to show."""


def clean_photo(file_obj: IO[bytes], mime: str, name: str) -> ContentFile:
    """Return the same photo, turned upright and with nothing but its pixels and colour profile."""
    fmt = _FORMAT_BY_MIME[mime]
    file_obj.seek(0)
    try:
        with Image.open(file_obj, formats=(fmt,)) as img:
            if img.width * img.height > settings.MAX_IMAGE_PIXELS:
                limit = settings.MAX_IMAGE_PIXELS // 1_000_000
                raise PhotoError(f"This photo is too large. Maximum is {limit} megapixels.")
            with _one_at_a_time:
                upright = ImageOps.exif_transpose(img)
                options = {**_SAVE_OPTIONS[fmt], "icc_profile": upright.info.get("icc_profile")}
                transparency = upright.info.get("transparency")
                # Pillow copies some metadata from here into the new file
                upright.info = {} if transparency is None else {"transparency": transparency}
                out = io.BytesIO()
                upright.save(out, format=fmt, **options)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise PhotoError("This photo could not be read. Try saving it again or use another one.") from exc
    return ContentFile(out.getvalue(), name=name)


def has_metadata(file_obj: IO[bytes]) -> bool:
    """True when a stored photo still carries EXIF, XMP or a comment."""
    file_obj.seek(0)
    with Image.open(file_obj, formats=tuple(IMAGE_FORMATS)) as img:
        img.load()  # PNG keeps some of it after the pixels
        text = getattr(img, "text", None)
        return bool(img.getexif() or text or {"exif", "xmp", "comment"} & set(img.info))
