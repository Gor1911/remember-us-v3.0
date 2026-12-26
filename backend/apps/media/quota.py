"""Storage limits: how much one account may keep on the server."""
from __future__ import annotations

import shutil

from django.conf import settings
from django.core.files.storage import FileSystemStorage, default_storage
from django.db.models import Q, Sum
from rest_framework.exceptions import APIException, ValidationError

from apps.media.models import MediaFile, MediaType
from apps.pages.models import MemorialPage
from apps.users.models import User


class StorageUnavailable(APIException):
    """503: the disk is nearly full, so uploads stop while the site keeps working."""

    status_code = 503
    default_detail = "Uploads are temporarily unavailable. Please try again later."
    default_code = "storage_unavailable"


def storage_limit(owner: User) -> int:
    """Bytes the account may use: a base amount plus an allowance per purchased memorial."""
    purchased = MemorialPage.objects.filter(owner=owner).filter(
        Q(is_paid=True) | Q(published_snapshot__isnull=False)
    )
    return (
        settings.STORAGE_QUOTA_BYTES
        + purchased.count() * settings.STORAGE_QUOTA_PER_PAID_PAGE_BYTES
    )


def storage_used(owner: User) -> int:
    """Bytes on disk, deleted files included until they are erased. Our own videos don't count."""
    files = MediaFile.all_objects.filter(page__owner=owner).exclude(
        media_type=MediaType.LIVING_PORTRAIT
    )
    return files.aggregate(total=Sum("file_size"))["total"] or 0


def check_upload_allowed(actor: User, page: MemorialPage, size: int) -> None:
    """Refuse an upload that does not fit. Call it inside the transaction that stores the file."""
    if isinstance(default_storage._wrapped, FileSystemStorage):
        free = shutil.disk_usage(default_storage.location).free
        if free - size < settings.MIN_FREE_DISK_BYTES:
            raise StorageUnavailable()
    if actor.is_admin:
        return
    # Parallel uploads to different pages of one account must not pass the check together.
    owner = User.objects.select_for_update().get(pk=page.owner_id)
    if storage_used(owner) + size > storage_limit(owner):
        raise ValidationError(
            {"file": "Your account has no storage left for this file. Contact support for help."}
        )
