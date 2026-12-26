"""Page actions beyond CRUD: access (link + QR), takedown, Living Portrait, public QR resolve."""
from __future__ import annotations

import os
from typing import Any

from django.core.files.base import ContentFile
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect
from rest_framework import status, viewsets
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.audit.utils import log_action
from apps.media.models import MediaFile, MediaType
from apps.media.quota import check_upload_allowed
from apps.media.signing import signed_file_url
from apps.media.transcode import TranscodeError, gif_to_mp4
from apps.notifications.services import queue_email
from apps.pages.models import AnimationStatus, MemorialPage
from apps.qr import services as qr_services
from apps.qr.models import QRCode
from apps.qr.utils import generate_qr_image, generate_unique_slug

from .exceptions import AnimationLocked
from .permissions import IsAdmin
from .serializers import (
    AnimationSourceSerializer,
    HideSerializer,
    LivingPortraitStatusSerializer,
    LivingPortraitUploadSerializer,
    MemorialPageDetailSerializer,
    animation_source_payload,
)
from .uploads import prepared_or_400
from .views import lock_page_or_404, record_qr_scan, success


def get_managed_page(request: Request, slug: str | None) -> MemorialPage:
    """Return the page for its owner or an admin; 404 for everyone else."""
    page = MemorialPage.objects.select_related("owner").filter(slug=slug).first()
    user = request.user
    if page is None or not (user.is_admin or page.owner_id == user.id):
        raise NotFound("Page not found.")
    return page


def build_access(request: Request, page: MemorialPage) -> dict[str, Any]:
    """PageAccess payload: the shareable link plus the state of the QR key."""
    qr = qr_services.get_qr(page)
    if qr is None:
        qr_data: dict[str, Any] = {
            "exists": False,
            "is_active": False,
            "qr_target_url": None,
            "image_url": None,
            "scan_count": 0,
            "last_scanned_at": None,
            "legacy_link_qr": False,
        }
    else:
        qr_data = {
            "exists": True,
            "is_active": qr.is_active,
            "qr_target_url": qr.target_url,
            "image_url": signed_file_url(request, qr, "qr"),
            "scan_count": qr.scan_count,
            "last_scanned_at": qr.last_scanned_at,
            "legacy_link_qr": qr.legacy_link_qr,
        }
    return {"memorial_url": page.memorial_url, "qr": qr_data}


class PageAccessViewSet(viewsets.ViewSet):
    """Web link + QR management for the page owner / admin."""

    permission_classes = [IsAuthenticated]
    throttle_scope: str | None = None  # set per-route in urls.py

    def access(self, request: Request, slug: str | None = None) -> Response:
        """Current link and QR state."""
        page = get_managed_page(request, slug)
        return success(build_access(request, page))

    def rotate_link(self, request: Request, slug: str | None = None) -> Response:
        """Issue a new web link (slug). The old one 404s immediately; the QR is unaffected."""
        page = get_managed_page(request, slug)
        page.slug = generate_unique_slug()
        page.save(update_fields=["slug", "updated_at"])
        log_action(request.user, "page.rotate_link", page)
        data = build_access(request, page)
        data["slug"] = page.slug
        return success(data)

    def qr_generate(self, request: Request, slug: str | None = None) -> Response:
        """Create the QR if missing (image encodes /q/<token>)."""
        page = get_managed_page(request, slug)
        _, created = qr_services.create_or_get_qr(page)
        log_action(request.user, "qr.generate", page, created=created)
        return success(
            build_access(request, page),
            status_code=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def _existing_qr(self, request: Request, slug: str | None) -> tuple[MemorialPage, QRCode]:
        """Page + its QR, 404 when the QR was never generated."""
        page = get_managed_page(request, slug)
        qr = qr_services.get_qr(page)
        if qr is None:
            raise NotFound("QR code not found.")
        return page, qr

    def qr_disable(self, request: Request, slug: str | None = None) -> Response:
        """Stop the QR from resolving (can be re-enabled)."""
        page, qr = self._existing_qr(request, slug)
        qr.is_active = False
        qr.save(update_fields=["is_active", "updated_at"])
        log_action(request.user, "qr.disable", page)
        return success(build_access(request, page))

    def qr_enable(self, request: Request, slug: str | None = None) -> Response:
        """Re-enable a disabled QR."""
        page, qr = self._existing_qr(request, slug)
        qr.is_active = True
        qr.save(update_fields=["is_active", "updated_at"])
        log_action(request.user, "qr.enable", page)
        return success(build_access(request, page))

    def qr_rotate(self, request: Request, slug: str | None = None) -> Response:
        """New QR token + image. Printed/engraved codes stop working."""
        page, qr = self._existing_qr(request, slug)
        qr_services.rotate_token(qr)
        log_action(request.user, "qr.rotate", page)
        return success(build_access(request, page))

    def qr_download(self, request: Request, slug: str | None = None) -> HttpResponse:
        """Download the QR as PNG or SVG (`?format=png|svg`, default png)."""
        _, qr = self._existing_qr(request, slug)
        fmt = request.query_params.get("format", "png").lower()
        if fmt == "png":
            body, content_type = generate_qr_image(qr.target_url), "image/png"
        elif fmt == "svg":
            body, content_type = qr_services.render_svg(qr.target_url), "image/svg+xml"
        else:
            raise ValidationError({"format": "Use png or svg."})
        response = HttpResponse(body, content_type=content_type)
        response["Content-Disposition"] = (
            f'attachment; filename="empire-of-legacy-qr-{qr.page.slug}.{fmt}"'
        )
        response["Cache-Control"] = "private, no-store"
        return response


class QRResolveViewSet(viewsets.ViewSet):
    """Public: turn a scanned QR token into the page slug."""

    permission_classes = [AllowAny]
    throttle_scope: str | None = None  # `scan`, set in urls.py

    @staticmethod
    def _slug(request: Request, token: str | None) -> str:
        """Slug for an active QR of a page guests may see (counts the scan), else a generic 404."""
        qr = (
            QRCode.objects.select_related("page")
            .filter(token=token or "", is_active=True)
            .first()
        )
        if qr is None or not qr.page.has_guest_version:
            raise NotFound("Not found.")
        if request.method != "HEAD":
            record_qr_scan(request, qr)
        return qr.page.slug

    def resolve(self, request: Request, token: str | None = None) -> Response:
        """Return {slug} (fallback page of the frontend)."""
        return success({"slug": self._slug(request, token)})

    def open(self, request: Request, token: str | None = None) -> HttpResponse:
        """Redirect a scanned code straight to the memorial. nginx sends /q/<token> here."""
        response = HttpResponseRedirect(f"/{self._slug(request, token)}")
        # Temporary and uncached: the family can replace the link or pause the code at any time.
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response


class PageAdminViewSet(viewsets.ViewSet):
    """Admin-only page actions: takedown and the manual Living Portrait workflow."""

    permission_classes = [IsAdmin]

    def _page(self, slug: str | None) -> MemorialPage:
        """Any non-deleted page by slug."""
        page = MemorialPage.objects.select_related("owner").filter(slug=slug).first()
        if page is None:
            raise NotFound("Page not found.")
        return page

    @staticmethod
    def _detail(request: Request, page: MemorialPage) -> dict[str, Any]:
        """Serialize the page detail for the requesting admin."""
        return MemorialPageDetailSerializer(page, context={"request": request}).data

    def hide(self, request: Request, slug: str | None = None) -> Response:
        """Take a page down."""
        page = self._page(slug)
        serializer = HideSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data["reason"]
        page.hide(reason)
        log_action(request.user, "page.hide", page, reason=reason)
        return success({"hidden": True})

    def unhide(self, request: Request, slug: str | None = None) -> Response:
        """Lift a takedown."""
        page = self._page(slug)
        page.unhide()
        log_action(request.user, "page.unhide", page)
        return success({"hidden": False})

    def living_portrait_upload(self, request: Request, slug: str | None = None) -> Response:
        """Store the finished video (an animated GIF is converted to MP4) and mark it `done`."""
        page = self._page(slug)
        serializer = LivingPortraitUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        upload = serializer.validated_data["file"]
        original_name = os.path.basename(upload.name)[:255]
        if serializer.is_gif:
            # Converted before the transaction: it can take a few seconds.
            try:
                mp4 = gif_to_mp4(upload)
            except TranscodeError as exc:
                raise ValidationError({"file": str(exc)}) from exc
            stem = os.path.splitext(original_name)[0] or "living-portrait"
            file_obj = ContentFile(mp4, name=f"{stem}.mp4")
        else:
            file_obj = prepared_or_400(upload, serializer.mime)
        with transaction.atomic():
            page = lock_page_or_404(pk=page.pk)
            newly_done = page.portrait_animation_status != AnimationStatus.DONE
            for old in page.media_files.filter(media_type=MediaType.LIVING_PORTRAIT):
                old.soft_delete()
            MediaFile.objects.create(
                page=page,
                uploaded_by=request.user,
                file=file_obj,
                original_filename=original_name,
                file_size=file_obj.size,
                mime_type=serializer.mime,
                media_type=MediaType.LIVING_PORTRAIT,
            )
            page.portrait_animation_status = AnimationStatus.DONE
            page.save(update_fields=["portrait_animation_status", "updated_at"])
        log_action(
            request.user, "living_portrait.upload", page,
            size=file_obj.size, converted_from_gif=serializer.is_gif,
        )
        if newly_done:  # replacing a finished video is a silent correction
            queue_email("portrait_ready", page.pk)
        return success(self._detail(request, page))

    def living_portrait_delete(self, request: Request, slug: str | None = None) -> Response:
        """Soft-delete the video; status goes back to `pending`."""
        with transaction.atomic():
            page = lock_page_or_404(slug=slug)
            for video in page.media_files.filter(media_type=MediaType.LIVING_PORTRAIT):
                video.soft_delete()
            page.portrait_animation_status = AnimationStatus.PENDING
            page.save(update_fields=["portrait_animation_status", "updated_at"])
        log_action(request.user, "living_portrait.delete", page)
        return success(self._detail(request, page))

    def living_portrait_status(self, request: Request, slug: str | None = None) -> Response:
        """Set processing / failed / pending by hand."""
        page = self._page(slug)
        serializer = LivingPortraitStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data["status"]
        page.portrait_animation_status = new_status
        page.save(update_fields=["portrait_animation_status", "updated_at"])
        log_action(request.user, "living_portrait.status", page, status=new_status)
        return success(self._detail(request, page))


class AnimationSourceViewSet(viewsets.ViewSet):
    """The photo the Living Portrait is made from (owner or admin).

    Not a content edit: guests never see this photo, so choosing it does not send a
    published memorial back to review. The owner may change it only until production
    starts (status none/pending); admins may change it at any time.
    """

    permission_classes = [IsAuthenticated]

    def _editable_page(
        self, request: Request, slug: str | None, *, lock: bool = False
    ) -> MemorialPage:
        page = get_managed_page(request, slug)
        if lock:  # production may have started since the first check
            page = lock_page_or_404(pk=page.pk)
        if not request.user.is_admin and not page.animation_source_editable:
            raise AnimationLocked()
        return page

    @staticmethod
    def _drop_uploaded_sources(page: MemorialPage, keep: MediaFile | None = None) -> None:
        """Soft-delete photos uploaded only as a source, except the one being kept."""
        stale = page.media_files.filter(media_type=MediaType.ANIMATION_SOURCE)
        if keep is not None:
            stale = stale.exclude(pk=keep.pk)
        for media in stale:
            media.soft_delete()

    def choose(self, request: Request, slug: str | None = None) -> Response:
        """Set the source: upload a new photo (`file`) or pick a stored one (`media_id`)."""
        page = self._editable_page(request, slug)
        serializer = AnimationSourceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        upload = prepared_or_400(data["file"], serializer.mime) if "file" in data else None

        with transaction.atomic():
            page = self._editable_page(request, slug, lock=True)
            if upload is not None:
                check_upload_allowed(request.user, page, upload.size)
                source = MediaFile.objects.create(
                    page=page,
                    uploaded_by=request.user,
                    file=upload,
                    original_filename=os.path.basename(data["file"].name)[:255],
                    file_size=upload.size,
                    mime_type=serializer.mime,
                    media_type=MediaType.ANIMATION_SOURCE,
                )
            else:
                source = page.media_files.filter(
                    id=data["media_id"],
                    media_type__in=(
                        MediaType.PORTRAIT, MediaType.PHOTO, MediaType.ANIMATION_SOURCE,
                    ),
                ).first()
                if source is None:
                    raise ValidationError({"media_id": "No such photo on this memorial."})
            self._drop_uploaded_sources(page, keep=source)
            page.animation_source = source
            page.save(update_fields=["animation_source", "updated_at"])
        log_action(
            request.user, "animation_source.set", page,
            media_id=str(source.id), media_type=source.media_type,
        )
        return success({"animation_source": animation_source_payload(request, page)})

    def reset(self, request: Request, slug: str | None = None) -> Response:
        """Go back to the main photo; a photo uploaded only as the source is removed."""
        page = self._editable_page(request, slug)
        with transaction.atomic():
            page = self._editable_page(request, slug, lock=True)
            self._drop_uploaded_sources(page)
            page.animation_source = None
            page.save(update_fields=["animation_source", "updated_at"])
        log_action(request.user, "animation_source.reset", page)
        return success({"animation_source": animation_source_payload(request, page)})
