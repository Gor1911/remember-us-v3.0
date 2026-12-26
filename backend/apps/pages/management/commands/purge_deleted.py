"""Erase what was deleted long ago, and old logs. Runs daily (see infra/backup.sh)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.utils import timezone

from apps.media.models import MediaFile
from apps.pages.models import MemorialPage, MilitaryAward, TimelineEntry
from apps.pages.snapshot import snapshot_media_ids
from apps.qr.models import QRCode, QRScanLog


def _erase_file(field: Any) -> None:
    """Remove a stored file. A file that is already gone is fine."""
    if field:
        field.storage.delete(field.name)


class Command(BaseCommand):
    help = "Erase memorials, photos and entries deleted more than PURGE_DELETED_AFTER_DAYS ago."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="Only list what would be erased")

    def handle(self, *args: Any, **options: Any) -> None:
        """Files go first, then their rows: an interrupted run is finished by the next one."""
        self.dry_run: bool = options["dry_run"]
        now = timezone.now()
        deleted_before = now - timedelta(days=settings.PURGE_DELETED_AFTER_DAYS)
        counts = {
            "memorials": self._pages(deleted_before),
            "files": self._media(deleted_before),
            "timeline entries and awards": self._entries(deleted_before),
            "log records": self._logs(now - timedelta(days=settings.LOG_RETENTION_DAYS)),
        }
        if not self.dry_run:
            call_command("flushexpiredtokens")
            call_command("clearsessions")
        verb = "Would erase" if self.dry_run else "Erased"
        self.stdout.write(f"{verb}: " + ", ".join(f"{n} {what}" for what, n in counts.items()))

    def _pages(self, before: datetime) -> int:
        """Deleted memorials. One with payments keeps an empty row: the payment refers to it."""
        done = 0
        stale = MemorialPage.all_objects.filter(
            is_deleted=True, updated_at__lt=before, purged_at__isnull=True
        )
        for pk in list(stale.values_list("pk", flat=True)):
            with transaction.atomic():
                # Checked again under the lock: it may have been restored meanwhile.
                page = stale.select_for_update().filter(pk=pk).first()
                if page is None:
                    continue
                done += 1
                paid = page.payments.model.all_objects.filter(page=page).exists()
                if self.dry_run:
                    kept = ", payment record kept" if paid else ""
                    self.stdout.write(f"memorial {page.pk} {page.full_name}{kept}")
                    continue
                for media in MediaFile.all_objects.filter(page=page):
                    _erase_file(media.file)
                for qr in QRCode.all_objects.filter(page=page):
                    _erase_file(qr.image)
                if paid:
                    self._empty(page)
                else:
                    page.delete()
        return done

    @staticmethod
    def _empty(page: MemorialPage) -> None:
        """Remove everything about the person and the family from a page kept for its payments."""
        page.animation_source = None
        page.first_name, page.last_name = "Deleted", "memorial"
        page.birth_date = page.death_date = page.service_start = page.service_end = None
        page.biography = page.military_rank = page.military_branch = ""
        page.portrait_animated_url = page.hidden_reason = page.moderation_note = ""
        page.published_snapshot = None
        page.purged_at = timezone.now()
        page.save()
        for related in ("media_files", "timeline_entries", "military_awards", "reports"):
            manager = getattr(page, related)
            manager.model.all_objects.filter(page=page).delete()
        QRCode.all_objects.filter(page=page).delete()

    def _media(self, before: datetime) -> int:
        """Deleted photos and videos of existing memorials, unless guests still see them."""
        done = 0
        stale = MediaFile.all_objects.filter(
            is_deleted=True, updated_at__lt=before, page__is_deleted=False
        )
        for pk, page_id in list(stale.values_list("pk", "page_id")):
            with transaction.atomic():
                page = MemorialPage.lock(pk=page_id)
                media = stale.filter(pk=pk).first()
                if page is None or media is None:
                    continue
                if str(pk) in snapshot_media_ids(page.published_snapshot):
                    continue
                done += 1
                if self.dry_run:
                    self.stdout.write(f"file {pk} ({media.media_type}) of {page.full_name}")
                    continue
                _erase_file(media.file)
                media.delete()
        return done

    def _entries(self, before: datetime) -> int:
        """Replaced timeline entries and awards. A published version holds its own copy."""
        return sum(
            self._delete(model.all_objects.filter(is_deleted=True, updated_at__lt=before))
            for model in (TimelineEntry, MilitaryAward)
        )

    def _logs(self, before: datetime) -> int:
        """QR scans and sign-in attempts."""
        return self._delete(QRScanLog.objects.filter(scanned_at__lt=before)) + sum(
            self._delete(model.objects.filter(attempt_time__lt=before))
            for model in (AccessAttempt, AccessFailureLog, AccessLog)
        )

    def _delete(self, rows: Any) -> int:
        """Count the rows, and delete them unless this is a dry run."""
        count = rows.count()
        if not self.dry_run:
            rows.delete()
        return count
