"""Add User.token_version and store existing emails in lowercase."""
from __future__ import annotations

from django.db import migrations, models


def lowercase_emails(apps, schema_editor) -> None:
    """Lowercase stored emails, skipping any that would collide with another account.

    Colliding pairs (``Anna@x.com`` and ``anna@x.com``) are left as they are: the login
    lookup picks the exact match, and an admin merges or deletes one by hand.
    """
    User = apps.get_model("users", "User")
    rows = list(User.objects.values_list("pk", "email"))
    counts: dict[str, int] = {}
    for _, email in rows:
        key = email.strip().lower()
        counts[key] = counts.get(key, 0) + 1
    for pk, email in rows:
        lowered = email.strip().lower()
        if lowered != email and counts[lowered] == 1:
            User.objects.filter(pk=pk).update(email=lowered)


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0002_terms_and_deletion"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="token_version",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.RunPython(lowercase_emails, migrations.RunPython.noop),
    ]
