"""Add photo captions to the published snapshots that already exist.

Until now a caption could not be changed after the upload, so the current captions of the
media in a snapshot are the approved ones.
"""
from __future__ import annotations

from django.db import migrations


def add_captions(apps, schema_editor) -> None:
    """Fill ``media_captions`` in every snapshot that has none."""
    MemorialPage = apps.get_model("pages", "MemorialPage")
    MediaFile = apps.get_model("media", "MediaFile")

    for page in MemorialPage._base_manager.filter(published_snapshot__isnull=False).iterator():
        snapshot = page.published_snapshot
        if "media_captions" in snapshot:
            continue
        snapshot["media_captions"] = {
            str(media_id): caption
            for media_id, caption in MediaFile._base_manager.filter(
                page_id=page.pk, id__in=snapshot.get("media_ids", [])
            ).exclude(caption="").values_list("id", "caption")
        }
        page.save(update_fields=["published_snapshot"])


class Migration(migrations.Migration):

    dependencies = [
        ("pages", "0008_memorialpage_animation_source"),
    ]

    operations = [
        migrations.RunPython(add_captions, migrations.RunPython.noop),
    ]
