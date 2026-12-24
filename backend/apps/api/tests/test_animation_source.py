"""Living Portrait source photo (owner choice) and GIF uploads of the finished portrait."""
from __future__ import annotations

import io
import shutil

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from PIL import Image
from rest_framework.test import APIClient

from apps.media.models import MediaFile, MediaType
from apps.media.signing import make_token
from apps.media.transcode import TranscodeError, gif_to_mp4
from apps.pages.models import AnimationStatus, MemorialPage, PageState

from .conftest import auth, png_upload

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


def src_url(page) -> str:
    return f"/api/v1/pages/{page.slug}/animation-source/"


def media_url(page) -> str:
    return f"/api/v1/pages/{page.slug}/media/"


def detail(client, page) -> dict:
    return client.get(f"/api/v1/pages/{page.slug}/").json()["data"]


def gif_upload(frames: int = 3, name: str = "portrait.gif") -> SimpleUploadedFile:
    """A small GIF with the given number of frames."""
    images = [Image.new("RGB", (9, 7), (40 * i, 80, 120)) for i in range(frames)]
    buf = io.BytesIO()
    images[0].save(buf, format="GIF", save_all=frames > 1, append_images=images[1:], duration=100, loop=0)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/gif")


def upload_photo(client, page, primary: bool = False) -> str:
    data = {"file": png_upload()}
    if primary:
        data["is_primary_portrait"] = "true"
    resp = client.post(media_url(page), data, format="multipart")
    assert resp.status_code == 201, resp.content
    return resp.json()["data"]["id"]


class TestAnimationSourceAccess:
    def test_roles(self, owner, other_owner, admin_user, draft_page):
        assert APIClient().post(src_url(draft_page), {"file": png_upload()}).status_code == 401
        other = auth(APIClient(), other_owner)
        assert other.post(src_url(draft_page), {"file": png_upload()}, format="multipart").status_code == 404
        assert other.delete(src_url(draft_page)).status_code == 404
        for user in (owner, admin_user):
            client = auth(APIClient(), user)
            resp = client.post(src_url(draft_page), {"file": png_upload()}, format="multipart")
            assert resp.status_code == 200, resp.content

    def test_payload_hidden_from_guests(self, owner, active_page):
        auth(APIClient(), owner).post(src_url(active_page), {"file": png_upload()}, format="multipart")
        assert "animation_source" not in detail(APIClient(), active_page)
        assert detail(auth(APIClient(), owner), active_page)["animation_source"]["media_type"] == "animation_source"


class TestChooseSource:
    def test_defaults_to_main_photo(self, owner, draft_page):
        client = auth(APIClient(), owner)
        assert detail(client, draft_page)["animation_source"] is None
        main_id = upload_photo(client, draft_page, primary=True)
        src = detail(client, draft_page)["animation_source"]
        assert src["id"] == main_id and src["media_type"] == "portrait" and src["file_url"]

    def test_upload_dedicated_photo_stays_out_of_gallery(self, owner, draft_page):
        client = auth(APIClient(), owner)
        resp = client.post(src_url(draft_page), {"file": png_upload()}, format="multipart")
        src = resp.json()["data"]["animation_source"]
        assert src["media_type"] == "animation_source"
        draft_page.refresh_from_db()
        assert str(draft_page.animation_source_id) == src["id"]
        assert detail(client, draft_page)["media_files"] == []
        assert client.get(media_url(draft_page)).json()["data"] == []
        # Not deletable through the gallery endpoint.
        assert client.delete(f"{media_url(draft_page)}{src['id']}/").status_code == 404

    def test_pick_gallery_photo_replaces_uploaded_source(self, owner, draft_page):
        client = auth(APIClient(), owner)
        client.post(src_url(draft_page), {"file": png_upload()}, format="multipart")
        photo_id = upload_photo(client, draft_page)
        resp = client.post(src_url(draft_page), {"media_id": photo_id}, format="json")
        assert resp.status_code == 200
        assert resp.json()["data"]["animation_source"] == {
            **resp.json()["data"]["animation_source"], "id": photo_id, "media_type": "photo",
        }
        assert not MediaFile.objects.filter(page=draft_page, media_type=MediaType.ANIMATION_SOURCE).exists()

    def test_rejects_foreign_or_non_photo_media(self, owner, admin_user, draft_page, active_page):
        client = auth(APIClient(), owner)
        foreign = MediaFile.objects.create(
            page=active_page, file=png_upload(), media_type=MediaType.PHOTO, mime_type="image/png",
        )
        video = MediaFile.objects.create(
            page=draft_page, file=SimpleUploadedFile("v.mp4", MP4),
            media_type=MediaType.LIVING_PORTRAIT, mime_type="video/mp4",
        )
        for media in (foreign, video):
            resp = client.post(src_url(draft_page), {"media_id": str(media.id)}, format="json")
            assert resp.status_code == 400

    def test_body_validation(self, owner, draft_page):
        client = auth(APIClient(), owner)
        assert client.post(src_url(draft_page), {}, format="multipart").status_code == 400
        both = {"file": png_upload(), "media_id": "00000000-0000-0000-0000-000000000000"}
        assert client.post(src_url(draft_page), both, format="multipart").status_code == 400
        not_image = SimpleUploadedFile("v.mp4", MP4, content_type="video/mp4")
        assert client.post(src_url(draft_page), {"file": not_image}, format="multipart").status_code == 400

    def test_deleted_choice_falls_back_to_main_photo(self, owner, draft_page):
        client = auth(APIClient(), owner)
        main_id = upload_photo(client, draft_page, primary=True)
        photo_id = upload_photo(client, draft_page)
        client.post(src_url(draft_page), {"media_id": photo_id}, format="json")
        client.delete(f"{media_url(draft_page)}{photo_id}/")
        assert detail(client, draft_page)["animation_source"]["id"] == main_id

    def test_reset_returns_to_main_photo(self, owner, draft_page):
        client = auth(APIClient(), owner)
        main_id = upload_photo(client, draft_page, primary=True)
        client.post(src_url(draft_page), {"file": png_upload()}, format="multipart")
        resp = client.delete(src_url(draft_page))
        assert resp.status_code == 200
        assert resp.json()["data"]["animation_source"]["id"] == main_id
        assert not MediaFile.objects.filter(page=draft_page, media_type=MediaType.ANIMATION_SOURCE).exists()


class TestSourceAndPublishing:
    def test_choosing_does_not_send_live_page_back_to_review(self, owner, active_page):
        snapshot = active_page.published_snapshot
        auth(APIClient(), owner).post(src_url(active_page), {"file": png_upload()}, format="multipart")
        active_page.refresh_from_db()
        assert active_page.state == PageState.ACTIVE
        assert active_page.published_snapshot == snapshot

    def test_snapshot_excludes_uploaded_source(self, owner, admin_user, draft_page):
        client = auth(APIClient(), owner)
        client.post(src_url(draft_page), {"file": png_upload()}, format="multipart")
        draft_page.submit_for_moderation()
        draft_page.approve(admin_user)
        assert draft_page.published_snapshot["media_ids"] == []
        assert detail(APIClient(), draft_page)["media_files"] == []

    def test_guest_token_cannot_load_uploaded_source(self, owner, active_page):
        auth(APIClient(), owner).post(src_url(active_page), {"file": png_upload()}, format="multipart")
        source = MediaFile.objects.get(page=active_page, media_type=MediaType.ANIMATION_SOURCE)
        token = make_token("media", source.id, "guest")
        assert Client().get(f"/media/s/{token}/{source.id.hex}.png").status_code == 404


class TestSourceLock:
    @pytest.mark.parametrize("status", [AnimationStatus.PROCESSING, AnimationStatus.DONE, AnimationStatus.FAILED])
    def test_owner_locked_once_production_started(self, owner, admin_user, active_page, status):
        active_page.portrait_animation_status = status
        active_page.save()
        client = auth(APIClient(), owner)
        resp = client.post(src_url(active_page), {"file": png_upload()}, format="multipart")
        assert resp.status_code == 409 and resp.json()["code"] == "ANIMATION_LOCKED"
        assert client.delete(src_url(active_page)).status_code == 409
        admin = auth(APIClient(), admin_user)
        assert admin.post(src_url(active_page), {"file": png_upload()}, format="multipart").status_code == 200

    @pytest.mark.parametrize("status", [AnimationStatus.NONE, AnimationStatus.PENDING])
    def test_owner_may_change_before_production(self, owner, active_page, status):
        active_page.portrait_animation_status = status
        active_page.save()
        resp = auth(APIClient(), owner).post(src_url(active_page), {"file": png_upload()}, format="multipart")
        assert resp.status_code == 200


class TestLivingPortraitGif:
    def lp_post(self, admin_user, page, file):
        return auth(APIClient(), admin_user).post(
            f"/api/v1/pages/{page.slug}/living-portrait/", {"file": file}, format="multipart"
        )

    def test_animated_gif_is_stored_as_mp4(self, admin_user, active_page, monkeypatch):
        monkeypatch.setattr("apps.api.page_actions.gif_to_mp4", lambda f: MP4)
        resp = self.lp_post(admin_user, active_page, gif_upload())
        assert resp.status_code == 200, resp.content
        media = MediaFile.objects.get(page=active_page, media_type=MediaType.LIVING_PORTRAIT)
        assert media.mime_type == "video/mp4" and media.file.name.endswith(".mp4")
        assert media.original_filename == "portrait.gif" and media.file_size == len(MP4)
        active_page.refresh_from_db()
        assert active_page.portrait_animation_status == AnimationStatus.DONE

    def test_single_frame_gif_rejected(self, admin_user, active_page):
        resp = self.lp_post(admin_user, active_page, gif_upload(frames=1))
        assert resp.status_code == 400 and "single frame" in resp.json()["error"]

    def test_gif_size_limit(self, admin_user, active_page, settings):
        settings.MAX_LIVING_PORTRAIT_GIF_BYTES = 10
        assert self.lp_post(admin_user, active_page, gif_upload()).status_code == 400

    def test_failed_conversion_changes_nothing(self, admin_user, active_page, monkeypatch):
        def boom(_f):
            raise TranscodeError("This GIF could not be converted.")

        monkeypatch.setattr("apps.api.page_actions.gif_to_mp4", boom)
        active_page.portrait_animation_status = AnimationStatus.PENDING
        active_page.save()
        resp = self.lp_post(admin_user, active_page, gif_upload())
        assert resp.status_code == 400 and "could not be converted" in resp.json()["error"]
        active_page.refresh_from_db()
        assert active_page.portrait_animation_status == AnimationStatus.PENDING
        assert not MediaFile.objects.filter(page=active_page, media_type=MediaType.LIVING_PORTRAIT).exists()

    def test_missing_ffmpeg_is_a_clear_error(self, settings):
        settings.FFMPEG_BINARY = "ffmpeg-that-does-not-exist"
        with pytest.raises(TranscodeError, match="not available"):
            gif_to_mp4(gif_upload())

    @pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
    def test_real_conversion(self):
        out = gif_to_mp4(gif_upload(frames=4))
        assert out[4:8] == b"ftyp"


class TestSourceInPageList:
    def listing(self, user) -> dict:
        data = auth(APIClient(), user).get("/api/v1/pages/").json()["data"]
        return {item["slug"]: item for item in data}

    def test_admin_sees_source_of_premium_pages_only(self, owner, admin_user, active_page, draft_page):
        client = auth(APIClient(), owner)
        main_id = upload_photo(client, draft_page, primary=True)
        client.post(src_url(active_page), {"file": png_upload()}, format="multipart")
        MemorialPage.objects.filter(pk__in=[active_page.pk, draft_page.pk]).update(package_type="premium")

        items = self.listing(admin_user)
        assert items[active_page.slug]["animation_source"]["media_type"] == "animation_source"
        assert items[draft_page.slug]["animation_source"]["id"] == main_id  # falls back to the main photo
        assert all(item["animation_source"] is None for item in self.listing(owner).values())

        MemorialPage.objects.filter(pk=draft_page.pk).update(package_type="standard")
        assert self.listing(admin_user)[draft_page.slug]["animation_source"] is None

    def test_no_query_per_page(self, owner, admin_user, django_assert_max_num_queries):
        for i in range(5):
            page = MemorialPage.objects.create(
                slug=f"pp{i}0-qq11-rr22", owner=owner, first_name="P", last_name=str(i),
                package_type="premium",
            )
            auth(APIClient(), owner).post(src_url(page), {"file": png_upload()}, format="multipart")
        with django_assert_max_num_queries(6):
            auth(APIClient(), admin_user).get("/api/v1/pages/")
