"""Photo captions: who may change them and when guests see them."""
from __future__ import annotations

import importlib

import pytest
from django.apps import apps as django_apps
from rest_framework.test import APIClient

from apps.media.models import MediaFile, MediaType
from apps.pages.models import MemorialPage, PageState
from apps.users.models import User, UserRole

from .conftest import auth, make_user, png_upload


def url(page: MemorialPage, suffix: str = "") -> str:
    return f"/api/v1/pages/{page.slug}/{suffix}"


def guest_captions(page: MemorialPage) -> list[str]:
    """Captions a visitor gets from the page, and a signed-in stranger from the media list."""
    detail = APIClient().get(url(page)).json()["data"]["media_files"]
    stranger = User.objects.filter(email="stranger@test.com").first() or make_user(
        "stranger@test.com", UserRole.GUEST
    )
    listed = auth(APIClient(), stranger).get(url(page, "media/")).json()["data"]
    assert [m["caption"] for m in detail] == [m["caption"] for m in listed]
    return [m["caption"] for m in detail]


@pytest.fixture
def photo(owner, admin_user, draft_page) -> MediaFile:
    """A photo with an approved caption on a live page."""
    resp = auth(APIClient(), owner).post(
        url(draft_page, "media/"), {"file": png_upload(), "caption": "By the lake"},
        format="multipart",
    )
    assert resp.status_code == 201 and resp.json()["data"]["caption"] == "By the lake"
    draft_page.submit_for_moderation()
    draft_page.approve(admin_user)
    return MediaFile.objects.select_related("page").get()


def patch(user, photo: MediaFile, caption, client: APIClient | None = None):
    client = client or auth(APIClient(), user)
    return client.patch(
        url(photo.page, f"media/{photo.pk}/"), {"caption": caption}, format="json"
    )


def test_owner_change_waits_for_review(owner, admin_user, photo):
    page = photo.page
    assert guest_captions(page) == ["By the lake"]
    assert patch(owner, photo, "  Summer 1962 ").json()["data"]["caption"] == "Summer 1962"
    page.refresh_from_db()
    assert page.state == PageState.MODERATION
    assert guest_captions(page) == ["By the lake"]
    live = auth(APIClient(), admin_user).get(url(page)).json()["data"]["media_files"]
    assert live[0]["caption"] == "Summer 1962"  # the reviewer sees the new text

    page.reject(admin_user, "no")
    assert guest_captions(page) == ["By the lake"]
    page.submit_for_moderation()
    page.approve(admin_user)
    assert guest_captions(page) == ["Summer 1962"]


def test_first_caption_and_clearing_are_reviewed(owner, admin_user, photo):
    page = photo.page
    patch(owner, photo, "")
    assert guest_captions(page) == ["By the lake"]
    page.refresh_from_db()
    page.approve(admin_user)
    assert guest_captions(page) == [""]
    patch(owner, photo, "New")
    assert guest_captions(page) == [""]


def test_same_caption_keeps_the_page_live(owner, photo):
    assert patch(owner, photo, "By the lake").status_code == 200
    photo.page.refresh_from_db()
    assert photo.page.state == PageState.ACTIVE


def test_admin_change_is_live_at_once_and_in_the_snapshot(owner, admin_user, photo):
    assert patch(admin_user, photo, "Fixed typo").status_code == 200
    photo.page.refresh_from_db()
    assert photo.page.state == PageState.ACTIVE
    assert guest_captions(photo.page) == ["Fixed typo"]
    patch(owner, photo, "Unapproved")
    assert guest_captions(photo.page) == ["Fixed typo"]


def test_deleted_photo_keeps_its_approved_caption_for_guests(owner, photo):
    auth(APIClient(), owner).delete(url(photo.page, f"media/{photo.pk}/"))
    assert guest_captions(photo.page) == ["By the lake"]


def test_others_cannot_change(other_owner, photo):
    assert patch(other_owner, photo, "x").status_code == 403
    assert patch(None, photo, "x", client=APIClient()).status_code == 401
    photo.refresh_from_db()
    assert photo.caption == "By the lake"


def test_photo_of_another_page_is_404(owner, admin_user, photo):
    other = MemorialPage.objects.create(slug="ot11-ot22-ot33", owner=owner, first_name="O")
    resp = auth(APIClient(), owner).patch(
        url(other, f"media/{photo.pk}/"), {"caption": "x"}, format="json"
    )
    assert resp.status_code == 404


@pytest.mark.parametrize("body", [{}, {"caption": "x" * 501}, {"caption": None}])
def test_invalid(owner, photo, body):
    resp = auth(APIClient(), owner).patch(
        url(photo.page, f"media/{photo.pk}/"), body, format="json"
    )
    assert resp.status_code == 400


def test_only_the_caption_can_change(owner, photo):
    auth(APIClient(), owner).patch(
        url(photo.page, f"media/{photo.pk}/"),
        {"caption": "ok", "media_type": "video", "order": 9, "is_primary_portrait": True},
        format="json",
    )
    photo.refresh_from_db()
    assert (photo.caption, photo.media_type, photo.order, photo.is_primary_portrait) == (
        "ok", MediaType.PHOTO, 0, False,
    )


def test_living_portrait_has_no_caption(admin_user, photo):
    MediaFile.objects.filter(pk=photo.pk).update(media_type=MediaType.LIVING_PORTRAIT)
    assert patch(admin_user, photo, "x").status_code == 404


def test_old_snapshot_hides_then_migration_restores(owner, photo):
    """Snapshots made before captions: nothing unapproved leaks, approved text is backfilled."""
    page = photo.page
    page.refresh_from_db()
    page.published_snapshot.pop("media_captions")
    page.state = PageState.MODERATION
    page.save()
    assert guest_captions(page) == [""]
    migration = importlib.import_module("apps.pages.migrations.0009_snapshot_media_captions")
    migration.add_captions(django_apps, None)
    assert guest_captions(page) == ["By the lake"]
    patch(owner, photo, "Unapproved")
    migration.add_captions(django_apps, None)  # a second run changes nothing
    assert guest_captions(page) == ["By the lake"]
