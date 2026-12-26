"""Quotas and rate limits that keep one account from exhausting the server."""
from __future__ import annotations

from collections import namedtuple

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.media.models import MediaFile
from apps.pages.models import MemorialPage

from .conftest import auth, png_upload

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
PAGE = {"first_name": "Jane", "last_name": "Smith", "biography": "She loved her garden and her family."}


def media_url(page: MemorialPage) -> str:
    return f"/api/v1/pages/{page.slug}/media/"


def make_page(owner, **extra) -> MemorialPage:
    return MemorialPage.objects.create(owner=owner, first_name="A", last_name="B", **extra)


class TestVideo:
    def test_owner_cannot_upload_a_video(self, api_client, owner, draft_page):
        upload = SimpleUploadedFile("v.mp4", MP4, content_type="video/mp4")
        response = auth(api_client, owner).post(media_url(draft_page), {"file": upload})
        assert response.status_code == 400
        assert not MediaFile.all_objects.exists()


class TestDrafts:
    def test_unpaid_drafts_are_limited(self, api_client, owner, settings):
        settings.MAX_UNPAID_DRAFTS = 2
        for _ in range(2):
            make_page(owner)
        response = auth(api_client, owner).post("/api/v1/pages/", PAGE, format="json")
        assert response.status_code == 400
        assert "2 unpaid" in response.data["error"]

    def test_paid_and_deleted_pages_do_not_count(self, api_client, owner, settings):
        settings.MAX_UNPAID_DRAFTS = 1
        make_page(owner, is_paid=True)
        make_page(owner).soft_delete()
        response = auth(api_client, owner).post("/api/v1/pages/", PAGE, format="json")
        assert response.status_code == 201

    def test_creating_and_deleting_in_a_loop_is_limited(self, api_client, owner, settings):
        settings.MAX_NEW_PAGES_PER_DAY = 2
        for _ in range(2):
            make_page(owner).soft_delete()
        response = auth(api_client, owner).post("/api/v1/pages/", PAGE, format="json")
        assert response.status_code == 400

    def test_biography_length(self, api_client, owner, settings):
        body = {**PAGE, "biography": "x" * (settings.MAX_BIOGRAPHY_LENGTH + 1)}
        response = auth(api_client, owner).post("/api/v1/pages/", body, format="json")
        assert response.status_code == 400


class TestStorage:
    def fill(self, page, size, **extra):
        return MediaFile.objects.create(page=page, file=png_upload(), file_size=size, **extra)

    def test_quota_spans_all_pages_and_counts_deleted_files(
        self, api_client, owner, draft_page, settings
    ):
        settings.STORAGE_QUOTA_BYTES = 1000
        self.fill(make_page(owner), 1000).soft_delete()
        response = auth(api_client, owner).post(media_url(draft_page), {"file": png_upload()})
        assert response.status_code == 400
        assert "storage" in response.data["error"].lower()

    def test_paid_page_adds_storage(self, api_client, owner, draft_page, settings):
        settings.STORAGE_QUOTA_BYTES = 1000
        settings.STORAGE_QUOTA_PER_PAID_PAGE_BYTES = 10_000
        self.fill(make_page(owner, is_paid=True), 1000)
        response = auth(api_client, owner).post(media_url(draft_page), {"file": png_upload()})
        assert response.status_code == 201

    def test_animation_source_upload_uses_the_same_quota(
        self, api_client, owner, draft_page, settings
    ):
        settings.STORAGE_QUOTA_BYTES = 1
        url = f"/api/v1/pages/{draft_page.slug}/animation-source/"
        response = auth(api_client, owner).post(url, {"file": png_upload()})
        assert response.status_code == 400

    def test_admin_is_not_limited(self, api_client, admin_user, draft_page, settings):
        settings.STORAGE_QUOTA_BYTES = 1
        response = auth(api_client, admin_user).post(media_url(draft_page), {"file": png_upload()})
        assert response.status_code == 201

    def test_uploads_stop_before_the_disk_is_full(
        self, api_client, owner, draft_page, monkeypatch, settings
    ):
        usage = namedtuple("usage", "total used free")
        free = settings.MIN_FREE_DISK_BYTES - 1
        monkeypatch.setattr("apps.media.quota.shutil.disk_usage", lambda p: usage(1, 1, free))
        response = auth(api_client, owner).post(media_url(draft_page), {"file": png_upload()})
        assert response.status_code == 503
        assert response.data["code"] == "STORAGE_UNAVAILABLE"


class TestRates:
    def test_reset_emails_per_address(self, api_client, owner):
        for i in range(5):  # another IP each time, another letter case
            email = owner.email.upper() if i % 2 else owner.email
            response = api_client.post(
                "/api/v1/auth/password-reset/", {"email": email}, REMOTE_ADDR=f"10.0.0.{i}"
            )
            assert response.status_code == 200
        assert len(mail.outbox) == 3

    @pytest.mark.django_db
    def test_registrations_per_ip(self, api_client):
        def register(i):
            return api_client.post(
                "/api/v1/auth/register/",
                {"email": f"u{i}@test.com", "password": "Garden-gate-41", "accept_terms": True},
                format="json",
            ).status_code

        codes = [register(i) for i in range(11)]
        assert codes[:10] == [201] * 10 and codes[10] == 429

    def test_writes_per_user(self, api_client, owner, draft_page):
        client = auth(api_client, owner)
        url = f"/api/v1/pages/{draft_page.slug}/"
        codes = {client.patch(url, {"first_name": "N"}, format="json").status_code for _ in range(61)}
        assert codes == {200, 429}
        assert client.get(url).status_code == 200  # reading still works
