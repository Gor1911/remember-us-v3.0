"""Reviewed version, stale copies, photo metadata, erasing deleted data, disputes, Django admin uploads."""
from __future__ import annotations

import io
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.forms import modelform_factory
from django.test import Client
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.api.serializers import MemorialPageUpdateSerializer
from apps.media.forms import MediaFileForm
from apps.media.images import has_metadata
from apps.media.models import MediaFile, MediaType
from apps.pages.models import MemorialPage, PageState, TimelineEntry
from apps.payments.issues import payment_issue
from apps.payments.models import Payment, PaymentStatus
from apps.payments.services import handle_event
from apps.qr.models import QRCode, QRScanLog

from .conftest import auth, png_upload

GPS_IFD, ORIENTATION, MAKE = 0x8825, 0x0112, 0x010F


def phone_photo(fmt: str = "JPEG", name: str = "sea.jpg") -> SimpleUploadedFile:
    """A photo with coordinates, a phone name and the "rotate me" flag."""
    img = Image.new("RGB", (40, 20), "navy")
    exif = Image.Exif()
    exif[ORIENTATION], exif[MAKE] = 6, "SecretPhone"
    exif.get_ifd(GPS_IFD).update({1: "N", 2: (55.0, 45.0, 0.0)})
    buf = io.BytesIO()
    extra = {"comment": b"SecretPhone"} if fmt == "JPEG" else {}
    img.save(buf, format=fmt, exif=exif, **extra)
    return SimpleUploadedFile(name, buf.getvalue())


def url(page, suffix: str = "") -> str:
    return f"/api/v1/pages/{page.slug}/{suffix}"


def age(obj, days: int = 31) -> None:
    """Pretend the row was last touched `days` ago."""
    type(obj).all_objects.filter(pk=obj.pk).update(updated_at=timezone.now() - timedelta(days=days))


class TestReviewedVersion:
    def test_edit_after_the_review_blocks_approval(self, owner, admin_user, active_page):
        family, admin = auth(APIClient(), owner), auth(APIClient(), admin_user)
        family.patch(url(active_page), {"first_name": "Janet"}, format="json")
        (row,) = admin.get("/api/v1/pages/moderation/").json()["data"]
        family.patch(url(active_page), {"first_name": "Something else"}, format="json")

        resp = admin.post(url(active_page, "approve/"), {"version": row["content_version"]}, format="json")
        assert resp.status_code == 409 and resp.json()["code"] == "CONTENT_CHANGED"
        assert admin.post(url(active_page, "approve/")).status_code == 409  # no version at all
        active_page.refresh_from_db()
        assert active_page.state == PageState.MODERATION

        fresh = admin.get(url(active_page)).json()["data"]["content_version"]
        ok = admin.post(url(active_page, "approve/"), {"version": fresh}, format="json")
        assert ok.status_code == 200

    def test_every_kind_of_edit_counts(self, owner, draft_page):
        client = auth(APIClient(), owner)

        def version() -> int:
            draft_page.refresh_from_db()
            return draft_page.content_version

        media = client.post(url(draft_page, "media/"), {"file": png_upload()}).json()["data"]
        assert version() == 1
        client.patch(url(draft_page, f"media/{media['id']}/"), {"caption": "At sea"}, format="json")
        assert version() == 2
        client.delete(url(draft_page, f"media/{media['id']}/"))
        assert version() == 3
        client.patch(url(draft_page), {"last_name": "Q"}, format="json")
        assert version() == 4

    def test_stale_copy_does_not_undo_a_payment(self, draft_page):
        stale = MemorialPage.objects.get(pk=draft_page.pk)
        MemorialPage.objects.filter(pk=draft_page.pk).update(is_paid=True, state=PageState.MODERATION)
        serializer = MemorialPageUpdateSerializer(stale, data={"first_name": "New"}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        draft_page.refresh_from_db()
        assert (draft_page.first_name, draft_page.is_paid, draft_page.state) == ("New", True, "moderation")


class TestPhotoMetadata:
    @pytest.mark.parametrize(("fmt", "name"), [("JPEG", "a.jpg"), ("PNG", "a.png"), ("WEBP", "a.webp")])
    def test_upload_loses_metadata_and_stays_upright(self, owner, draft_page, fmt, name):
        source = phone_photo(fmt, name)
        assert has_metadata(source)
        source.seek(0)
        resp = auth(APIClient(), owner).post(url(draft_page, "media/"), {"file": source})
        assert resp.status_code == 201
        media = MediaFile.objects.get()
        raw = Path(media.file.path).read_bytes()
        assert b"SecretPhone" not in raw and media.file_size == len(raw)
        assert media.original_filename == name
        with media.file.open("rb") as stored:
            assert not has_metadata(stored)
        with Image.open(media.file.path) as img:
            assert img.size == (20, 40) and img.format == fmt

    def test_animation_source_loses_metadata(self, owner, draft_page):
        auth(APIClient(), owner).post(url(draft_page, "animation-source/"), {"file": phone_photo()})
        assert b"SecretPhone" not in Path(MediaFile.objects.get().file.path).read_bytes()

    def test_too_many_pixels(self, owner, draft_page, settings):
        settings.MAX_IMAGE_PIXELS = 100
        resp = auth(APIClient(), owner).post(url(draft_page, "media/"), {"file": phone_photo()})
        assert resp.status_code == 400 and "too large" in resp.json()["error"]

    def test_command_cleans_old_photos_once(self, draft_page, capsys):
        media = MediaFile.objects.create(
            page=draft_page, file=phone_photo(), mime_type="image/jpeg", media_type=MediaType.PHOTO
        )
        before = Path(media.file.path)
        call_command("strip_photo_metadata", "--dry-run")
        assert b"SecretPhone" in before.read_bytes()
        assert "would be cleaned: 1" in capsys.readouterr().out
        call_command("strip_photo_metadata")
        media.refresh_from_db()
        assert b"SecretPhone" not in Path(media.file.path).read_bytes()
        call_command("strip_photo_metadata")
        assert "cleaned: 0" in capsys.readouterr().out

    @pytest.mark.real_ffmpeg
    @pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
    def test_video_loses_metadata(self, admin_user, active_page, tmp_path):
        clip = tmp_path / "clip.mp4"
        subprocess.run(  # noqa: S603
            [shutil.which("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i", "color=red:s=16x16:d=1",
             "-pix_fmt", "yuv420p", "-metadata", "comment=SecretPhone",
             "-metadata", "location=+55.75+37.61/", str(clip)],
            check=True,
        )
        assert b"SecretPhone" in clip.read_bytes()
        resp = auth(APIClient(), admin_user).post(
            url(active_page, "living-portrait/"), {"file": SimpleUploadedFile("c.mp4", clip.read_bytes())}
        )
        assert resp.status_code == 200, resp.json()
        media = MediaFile.objects.get(media_type=MediaType.LIVING_PORTRAIT)
        raw = Path(media.file.path).read_bytes()
        assert media.file_size == len(raw) > 0
        assert b"SecretPhone" not in raw and b"+55.75" not in raw


class TestPurge:
    @staticmethod
    def photo(page) -> MediaFile:
        return MediaFile.objects.create(
            page=page, file=png_upload(), mime_type="image/png", media_type=MediaType.PHOTO
        )

    def test_photo_in_the_published_version_survives(self, owner, admin_user, draft_page):
        kept, dropped = self.photo(draft_page), self.photo(draft_page)
        draft_page.submit_for_moderation()
        dropped.soft_delete()
        draft_page.approve(admin_user)
        auth(APIClient(), owner).delete(url(draft_page, f"media/{kept.pk}/"))
        paths = [Path(kept.file.path), Path(dropped.file.path)]
        call_command("purge_deleted")
        assert all(p.exists() for p in paths)  # too early
        age(kept)
        age(dropped)
        call_command("purge_deleted", "--dry-run")
        assert all(p.exists() for p in paths)
        call_command("purge_deleted")
        assert [p.exists() for p in paths] == [True, False]
        assert MediaFile.all_objects.filter(pk=kept.pk).exists()

    def test_deleted_memorial_is_erased_with_its_files(self, owner, draft_page):
        media = self.photo(draft_page)
        auth(APIClient(), owner).post(url(draft_page, "qr/generate/"))
        qr = QRCode.objects.get()
        files = [Path(media.file.path), Path(qr.image.path)]
        draft_page.soft_delete()
        age(draft_page)
        call_command("purge_deleted")
        assert not any(p.exists() for p in files)
        assert not MemorialPage.all_objects.exists() and not MediaFile.all_objects.exists()

    def test_paid_memorial_keeps_only_an_empty_row(self, owner, active_page):
        media = self.photo(active_page)
        TimelineEntry.objects.create(page=active_page, year=1950, title="Born")
        Payment.objects.create(page=active_page, user=owner, package="standard", amount_cents=9900,
                               stripe_session_id="cs_1", status=PaymentStatus.PAID)
        active_page.soft_delete()
        age(active_page)
        call_command("purge_deleted")
        page = MemorialPage.all_objects.get()
        assert page.purged_at and page.published_snapshot is None and "Jane" not in str(page)
        assert not Path(media.file.path).exists()
        assert not TimelineEntry.all_objects.exists() and Payment.objects.get().page_id == page.pk
        age(page)
        call_command("purge_deleted")
        assert MemorialPage.all_objects.get().purged_at == page.purged_at

    def test_old_scans(self, owner, active_page):
        auth(APIClient(), owner).post(url(active_page, "qr/generate/"))
        logs = [QRScanLog.objects.create(qr_code=QRCode.objects.get()) for _ in range(2)]
        QRScanLog.objects.filter(pk=logs[0].pk).update(scanned_at=timezone.now() - timedelta(days=91))
        call_command("purge_deleted")
        assert QRScanLog.objects.get() == logs[1]


class TestPaymentIssues:
    @pytest.fixture
    def payment(self, owner, active_page) -> Payment:
        MemorialPage.objects.filter(pk=active_page.pk).update(is_paid=True, package_type="standard")
        return Payment.objects.create(
            page=active_page, user=owner, package="standard", amount_cents=9900,
            stripe_session_id="cs_1", stripe_payment_intent_id="pi_1", status=PaymentStatus.PAID,
        )

    @staticmethod
    def issue(payment) -> str | None:
        return payment_issue(MemorialPage.objects.get(pk=payment.page_id))

    @staticmethod
    def dispute(status: str) -> None:
        handle_event({"type": "charge.dispute.updated",
                      "data": {"object": {"payment_intent": "pi_1", "status": status}}})

    def test_refund_is_flagged_and_not_undone_by_a_repeated_event(self, payment, admin_user, owner):
        handle_event({"type": "charge.refunded", "data": {"object": {"payment_intent": "pi_1", "refunded": True}}})
        handle_event({"type": "checkout.session.completed", "data": {"object": {
            "id": "cs_1", "payment_status": "paid", "payment_intent": "pi_1"}}})
        payment.refresh_from_db()
        assert payment.status == PaymentStatus.REFUNDED and self.issue(payment) == "refunded"
        for user, seen in ((admin_user, "refunded"), (owner, None)):
            (row,) = auth(APIClient(), user).get("/api/v1/pages/").json()["data"]
            assert row["payment_issue"] == seen
        assert APIClient().get(url(payment.page)).status_code == 200  # never hidden by itself

    def test_refunded_duplicate_is_not_an_issue(self, payment, owner):
        Payment.objects.create(page=payment.page, user=owner, package="standard", amount_cents=9900,
                               stripe_session_id="cs_2", status=PaymentStatus.REFUNDED)
        assert self.issue(payment) is None

    def test_dispute(self, payment):
        self.dispute("needs_response")
        assert self.issue(payment) == "disputed"
        self.dispute("won")
        self.dispute("under_review")  # arrived late
        assert self.issue(payment) is None

    def test_lost_dispute(self, payment):
        self.dispute("lost")
        assert self.issue(payment) == "dispute_lost"

    def test_test_mode_event_on_a_live_key(self, payment, settings):
        settings.STRIPE_SECRET_KEY = "sk_live_x"
        event = {"type": "charge.refunded", "livemode": False,
                 "data": {"object": {"payment_intent": "pi_1", "refunded": True}}}
        handle_event(event)
        payment.refresh_from_db()
        assert payment.status == PaymentStatus.PAID
        handle_event({**event, "livemode": True})
        payment.refresh_from_db()
        assert payment.status == PaymentStatus.REFUNDED


class TestDjangoAdmin:
    @staticmethod
    def form(page, upload, media_type="photo") -> MediaFileForm:
        form = modelform_factory(MediaFile, form=MediaFileForm, fields=["page", "file", "media_type", "order"])
        return form({"page": page.pk, "media_type": media_type, "order": 0}, {"file": upload})

    def test_disguised_file_is_refused(self, draft_page):
        page = SimpleUploadedFile("x.jpg", b"<html><script>alert(1)</script></html>", "image/jpeg")
        assert "file" in self.form(draft_page, page).errors
        assert "media_type" in self.form(draft_page, phone_photo(), "video").errors

    def test_photo_is_cleaned_and_described(self, draft_page):
        form = self.form(draft_page, phone_photo())
        assert form.is_valid(), form.errors
        media = form.save()
        assert media.mime_type == "image/jpeg" and media.file_size > 0
        assert b"SecretPhone" not in Path(media.file.path).read_bytes()

    def test_page_form_cannot_publish(self, admin_user, draft_page):
        admin_user.is_superuser = True
        admin_user.save()
        client = Client()
        client.force_login(admin_user, backend="django.contrib.auth.backends.ModelBackend")
        address = f"/admin/pages/memorialpage/{draft_page.pk}/change/"
        assert client.get(address).status_code == 200
        inlines = {
            f"{prefix}-{key}": 0
            for prefix in ("timeline_entries", "military_awards", "media_files")
            for key in ("TOTAL_FORMS", "INITIAL_FORMS")
        }
        form = {**inlines, "owner": draft_page.owner_id, "state": "active", "page_type": "civilian",
                "first_name": "New", "last_name": "P", "portrait_animation_status": "none"}
        assert b"moderation queue" in client.post(address, form).content
        MemorialPage.objects.filter(pk=draft_page.pk).update(package_type="")
        assert client.post(address, {**form, "state": "draft"}).status_code == 302
        draft_page.refresh_from_db()
        assert (draft_page.first_name, draft_page.state, draft_page.content_version) == ("New", "draft", 1)

    def test_unknown_type_is_a_download(self, owner, draft_page):
        media = MediaFile.objects.create(
            page=draft_page, file=SimpleUploadedFile("x.html", b"<script>1</script>"),
            media_type=MediaType.DOCUMENT, mime_type="text/html",
        )
        (row,) = auth(APIClient(), owner).get(url(draft_page, "media/")).json()["data"]
        served = Client().get(row["file_url"].replace("http://testserver", ""))
        assert served["Content-Disposition"] == "attachment" and str(media.pk) == row["id"]
        assert served["Content-Type"] == "application/octet-stream"
