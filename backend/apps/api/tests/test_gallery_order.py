"""Gallery photos keep the order in which the family added them."""
from __future__ import annotations

from rest_framework.test import APIClient

from apps.media.models import MediaFile

from .conftest import auth, png_upload


def add(client: APIClient, page, caption: str, **extra) -> str:
    resp = client.post(
        f"/api/v1/pages/{page.slug}/media/",
        {"file": png_upload(), "caption": caption, **extra}, format="multipart",
    )
    assert resp.status_code == 201, resp.content
    return resp.json()["data"]["id"]


def gallery(client: APIClient, page) -> list[str]:
    files = client.get(f"/api/v1/pages/{page.slug}/").json()["data"]["media_files"]
    return [m["caption"] for m in files if m["media_type"] == "photo"]


def test_photos_keep_upload_order(owner, admin_user, draft_page):
    client = auth(APIClient(), owner)
    add(client, draft_page, "", is_primary_portrait=True)
    add(client, draft_page, "a")
    middle = add(client, draft_page, "b")
    add(client, draft_page, "c")
    assert gallery(client, draft_page) == ["a", "b", "c"]
    client.delete(f"/api/v1/pages/{draft_page.slug}/media/{middle}/")
    add(client, draft_page, "d")
    assert gallery(client, draft_page) == ["a", "c", "d"]

    draft_page.submit_for_moderation()
    draft_page.approve(admin_user)
    assert gallery(APIClient(), draft_page) == ["a", "c", "d"]
    add(client, draft_page, "e")  # in review: guests keep the approved gallery
    assert gallery(APIClient(), draft_page) == ["a", "c", "d"]


def test_existing_galleries_do_not_move(owner, draft_page):
    """Photos stored before this rule all have order 0 and are shown newest first."""
    client = auth(APIClient(), owner)
    for caption in ("old", "newer"):
        add(client, draft_page, caption)
    MediaFile.objects.update(order=0)
    before = gallery(client, draft_page)
    add(client, draft_page, "added now")
    assert before == ["newer", "old"]
    assert gallery(client, draft_page) == [*before, "added now"]
