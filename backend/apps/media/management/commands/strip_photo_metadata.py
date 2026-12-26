"""Remove EXIF and other metadata from photos uploaded before that was done on upload."""
from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction

from apps.media.images import PhotoError, clean_photo, has_metadata
from apps.media.models import MediaFile


class Command(BaseCommand):
    help = "Rewrite stored photos without EXIF, XMP and comments (place of shooting, phone, time)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="Only list the photos")

    def handle(self, *args: Any, **options: Any) -> None:
        """Go through every stored photo, deleted ones included. Safe to run again."""
        changed = failed = 0
        photos = MediaFile.all_objects.filter(mime_type__startswith="image/")
        for pk in list(photos.values_list("pk", flat=True)):
            with transaction.atomic():
                media = MediaFile.all_objects.select_for_update().filter(pk=pk).first()
                if media is None or not media.file:
                    continue
                try:
                    with media.file.open("rb") as stored:
                        if not has_metadata(stored):
                            continue
                        if not options["dry_run"]:
                            cleaned = clean_photo(stored, media.mime_type, media.file.name)
                except (OSError, PhotoError) as exc:
                    failed += 1
                    self.stderr.write(f"{media.pk}: skipped, {exc}")
                    continue
                changed += 1
                self.stdout.write(f"{media.pk} (memorial {media.page_id})")
                if options["dry_run"]:
                    continue
                old_name, storage = media.file.name, media.file.storage
                media.file.save(cleaned.name, cleaned, save=False)
                media.file_size = cleaned.size
                media.save(update_fields=["file", "file_size", "updated_at"])
                transaction.on_commit(lambda name=old_name, st=storage: st.delete(name))
        verb = "would be cleaned" if options["dry_run"] else "cleaned"
        self.stdout.write(f"Photos {verb}: {changed}; could not be read: {failed}")
