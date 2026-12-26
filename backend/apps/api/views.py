"""DRF viewsets — all responses wrapped in { success, data } envelope."""
from __future__ import annotations

import logging
import os
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Max, Prefetch, QuerySet
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.utils import log_action
from apps.media.models import NON_GALLERY_TYPES, MediaFile, MediaType
from apps.media.quota import check_upload_allowed
from apps.notifications.services import queue_email
from apps.pages.models import MemorialPage, PageState
from apps.qr.models import QRCode, QRScanLog
from apps.users.models import User

from .auth import clear_refresh_cookie, refresh_token_from
from .exceptions import ContentChanged, PaymentRequired
from .export import build_export_zip
from .permissions import (
    CanAccessMemorialPage,
    IsAdmin,
)
from .serializers import (
    MediaCaptionSerializer,
    MediaFileSerializer,
    MediaUploadSerializer,
    MemorialPageCreateSerializer,
    MemorialPageDetailSerializer,
    MemorialPageListSerializer,
    MemorialPageUpdateSerializer,
    UserCreateSerializer,
    UserDetailSerializer,
    guest_media_files,
    is_privileged,
)
from .throttling import allow_reset_email
from .uploads import prepared_or_400

logger = logging.getLogger(__name__)


def success(data=None, status_code: int = status.HTTP_200_OK) -> Response:
    """Return standard success envelope."""
    return Response({"success": True, "data": data}, status=status_code)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


class AuthViewSet(viewsets.ViewSet):
    """Registration endpoint. JWT tokens via simplejwt /api/v1/token/."""

    permission_classes = [AllowAny]
    throttle_scope: str | None = None  # set per-route in urls.py

    def get_permissions(self):
        """Registration and password reset are open; everything else requires a login."""
        if self.action in ("register", "password_reset", "password_reset_confirm", "logout"):
            return [AllowAny()]
        return [IsAuthenticated()]

    @action(detail=False, methods=["post"])
    def register(self, request: Request) -> Response:
        """Create a new user account."""
        accepted = serializers.BooleanField(default=False).run_validation(
            request.data.get("accept_terms", False)
        )
        if accepted is not True:
            raise ValidationError("You must accept the Terms of Service and Privacy Policy.")
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return success(
            UserDetailSerializer(user).data,
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="password-reset")
    def password_reset(self, request: Request) -> Response:
        """Email a reset link. Always 200 for a well-formed email (no enumeration)."""
        email = request.data.get("email")
        try:
            if not isinstance(email, str):
                raise DjangoValidationError("Enter a valid email address.")
            email = email.strip()
            validate_email(email)
        except DjangoValidationError:
            raise ValidationError({"email": "Enter a valid email address."}) from None
        user = User.objects.filter(email__iexact=email, is_active=True, is_deleted=False).first()
        if allow_reset_email(email) and user is not None:
            # Sent by the worker: a mail failure must not change the response, otherwise the
            # status would reveal the account.
            queue_email("password_reset", user.pk)
        return success(None)

    @action(detail=False, methods=["post"], url_path="password-reset/confirm")
    def password_reset_confirm(self, request: Request) -> Response:
        """Set a new password using the emailed uid + token."""
        uid, token, password = (request.data.get(k) for k in ("uid", "token", "password"))
        invalid = Response(
            {"success": False, "error": "Invalid or expired reset link.", "code": "INVALID_TOKEN"},
            status=status.HTTP_400_BAD_REQUEST,
        )
        if not isinstance(password, str) or not password:
            raise ValidationError({"password": "This field is required."})
        if not (isinstance(uid, str) and uid and isinstance(token, str) and token):
            return invalid
        try:
            user_pk = UUID(force_str(urlsafe_base64_decode(uid)))
        except (ValueError, TypeError, OverflowError):
            return invalid
        user = User.objects.filter(pk=user_pk, is_active=True, is_deleted=False).first()
        if user is None or not default_token_generator.check_token(user, token):
            return invalid
        try:
            validate_password(password, user)
        except DjangoValidationError as exc:
            raise ValidationError({"password": list(exc.messages)}) from None
        user.set_password(password)
        user.save(update_fields=["password"])
        # A reset usually means the account may be compromised: sign out every device.
        user.revoke_tokens()
        return success(None)

    @action(detail=False, methods=["post"])
    def logout(self, request: Request) -> Response:
        """Blacklist the given refresh token. Always 200, also for unknown or expired tokens.

        Open to anonymous calls: the access token may already have expired, and holding
        the refresh token is proof enough to end its own session.
        """
        refresh = refresh_token_from(request)
        if refresh:
            try:
                RefreshToken(refresh).blacklist()
            except TokenError:
                pass
        response = success(None)
        clear_refresh_cookie(response)
        return response

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def me(self, request: Request) -> Response:
        """Return current user profile."""
        return success(UserDetailSerializer(request.user).data)

    @action(detail=False, methods=["post"], url_path="me/delete", permission_classes=[IsAuthenticated])
    def delete_account(self, request: Request) -> Response:
        """Permanently deactivate and anonymize the current account (soft delete)."""
        user = request.user
        password = request.data.get("password")
        if not isinstance(password, str) or not password or not user.check_password(password):
            return Response(
                {"success": False, "error": "Incorrect password.", "code": "INVALID_PASSWORD"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if user.is_last_active_admin():
            return Response(
                {
                    "success": False,
                    "error": (
                        "You are the only administrator. Assign another administrator "
                        "before deleting this account."
                    ),
                    "code": "LAST_ADMIN",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.delete_account()
        log_action(user, "account.delete", user)
        return success(None)


# ---------------------------------------------------------------------------
# Memorial Pages
# ---------------------------------------------------------------------------


class MemorialPageViewSet(viewsets.ViewSet):
    """CRUD + state transitions for memorial pages."""

    throttle_scope: str | None = None  # set per-route in urls.py

    def get_permissions(self):
        if self.action in ["retrieve", "scan"]:
            return [AllowAny()]
        if self.action in ["approve", "reject", "list_moderation"]:
            return [IsAdmin()]
        return [IsAuthenticated()]

    def list(self, request: Request) -> Response:
        """List owner's pages (or all pages for admin)."""
        if request.user.is_admin:
            qs = MemorialPage.objects.all()
        else:
            qs = MemorialPage.objects.filter(owner=request.user)
        serializer = MemorialPageListSerializer(
            _with_list_relations(qs), many=True, context={"request": request}
        )
        return success(serializer.data)

    def create(self, request: Request) -> Response:
        """Create a new memorial page (Owner only)."""
        if not request.user.can_edit:
            return Response(
                {"success": False, "error": "Only owners can create pages.", "code": "FORBIDDEN"},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = MemorialPageCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            if not request.user.is_admin:
                _check_page_limits(request.user)
            page = serializer.save()
        return success(
            MemorialPageDetailSerializer(page, context={"request": request}).data,
            status_code=status.HTTP_201_CREATED,
        )

    def retrieve(self, request: Request, slug: str | None = None) -> Response:
        """Retrieve a memorial page by hashed slug."""
        page = get_object_or_404(MemorialPage, slug=slug)
        permission = CanAccessMemorialPage()
        if not permission.has_object_permission(request, self, page):
            return Response(
                {"success": False, "error": "Page not found.", "code": "NOT_FOUND"},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = MemorialPageDetailSerializer(page, context={"request": request})
        return success(serializer.data)

    def update(self, request: Request, slug: str | None = None) -> Response:
        """Update memorial page content."""
        # One transaction: guests never observe unapproved content on an ACTIVE page.
        with transaction.atomic():
            page = lock_page_or_404(slug=slug)
            self._check_page_ownership(request, page)
            serializer = MemorialPageUpdateSerializer(page, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            page.register_edit(by_admin=request.user.is_admin)
        log_action(request.user, "page.update", page, fields=sorted(serializer.validated_data))
        return success(
            MemorialPageDetailSerializer(page, context={"request": request}).data
        )

    def destroy(self, request: Request, slug: str | None = None) -> Response:
        """Soft-delete a memorial page."""
        with transaction.atomic():
            page = lock_page_or_404(slug=slug)
            self._check_page_ownership(request, page)
            page.soft_delete()
        log_action(request.user, "page.delete", page)
        return success(None, status_code=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def submit(self, request: Request, slug: str | None = None) -> Response:
        """Submit page for moderation (DRAFT → MODERATION)."""
        with transaction.atomic():
            page = lock_page_or_404(slug=slug, owner=request.user)
            # A page that was approved before (has a published version) resubmits edits for free.
            if (
                page.state == PageState.DRAFT
                and not page.is_paid
                and not page.has_published_version
                and not request.user.is_admin
            ):
                raise PaymentRequired()
            page.submit_for_moderation()
        return success({"state": page.state})

    @action(detail=True, methods=["post"], permission_classes=[IsAdmin])
    def approve(self, request: Request, slug: str | None = None) -> Response:
        """Approve page (MODERATION → ACTIVE). Admin only.

        ``version`` in the body is the ``content_version`` the admin has seen: an edit that
        arrived after that must be reviewed first.
        """
        with transaction.atomic():
            page = lock_page_or_404(slug=slug)
            if page.state == PageState.MODERATION and (
                request.data.get("version") != page.content_version
            ):
                raise ContentChanged()
            first_approval = not page.has_published_version
            page.approve(request.user)
        log_action(request.user, "page.approve", page)
        queue_email("page_approved" if first_approval else "edit_approved", page.pk)
        return success({"state": page.state})

    @action(detail=True, methods=["post"], permission_classes=[IsAdmin])
    def reject(self, request: Request, slug: str | None = None) -> Response:
        """Reject page back to DRAFT with a note. Admin only."""
        note = request.data.get("note", "")
        with transaction.atomic():
            page = lock_page_or_404(slug=slug)
            page.reject(request.user, note=note)
        log_action(request.user, "page.reject", page, has_note=bool(note))
        queue_email("changes_requested", page.pk)
        return success({"state": page.state, "moderation_note": page.moderation_note})

    @action(detail=False, methods=["get"], url_path="moderation", permission_classes=[IsAdmin])
    def list_moderation(self, request: Request) -> Response:
        """List all pages pending moderation. Admin only.

        Payment is enforced at submit; owner edits of pages approved before payments
        existed also land here unpaid and must not be hidden from review.
        """
        qs = _with_list_relations(MemorialPage.objects.filter(state=PageState.MODERATION))
        serializer = MemorialPageListSerializer(qs, many=True, context={"request": request})
        return success(serializer.data)

    @action(
        detail=True,
        methods=["get"],
        permission_classes=[AllowAny],
        url_path="scan",
    )
    def scan(self, request: Request, slug: str | None = None) -> Response:
        """Public QR scan endpoint — throttled with the `scan` scope.

        Works for any page with a guest version (live, or last approved while an
        edit is in review).
        """
        page = get_object_or_404(MemorialPage, slug=slug)
        if not page.has_guest_version:
            raise NotFound("Page not found.")

        qr = QRCode.objects.filter(page=page).first()
        if qr is not None:
            record_qr_scan(request, qr)

        return success({"slug": page.slug, "redirect": page.memorial_url})

    @action(detail=True, methods=["get"], url_path="export")
    def export(self, request: Request, slug: str | None = None) -> Response:
        """Download all page data and media as a ZIP (page owner or admin)."""
        page = get_object_or_404(MemorialPage, slug=slug)
        if not (request.user.is_admin or page.owner_id == request.user.id):
            return Response(
                {"success": False, "error": "Page not found.", "code": "NOT_FOUND"},
                status=status.HTTP_404_NOT_FOUND,
            )
        archive = build_export_zip(page)
        log_action(request.user, "page.export", page)
        return FileResponse(
            archive,
            as_attachment=True,
            filename=f"empire-of-legacy-{page.slug}.zip",
            content_type="application/zip",
        )

    def _check_page_ownership(self, request: Request, page: MemorialPage) -> None:
        """Raise 403 if user doesn't own the page and is not admin."""
        if not (request.user.is_admin or page.owner == request.user):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You don't have permission to modify this page.")


# ---------------------------------------------------------------------------
# Media Upload
# ---------------------------------------------------------------------------


class MediaFileViewSet(viewsets.ViewSet):
    """Upload and manage media files for memorial pages."""

    permission_classes = [IsAuthenticated]

    def _get_page(self, slug: str, request: Request) -> MemorialPage:
        """Get page and verify write access."""
        page = get_object_or_404(MemorialPage, slug=slug)
        if not (request.user.is_admin or page.owner == request.user):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("No access to this page.")
        return page

    def list(self, request: Request, page_slug: str | None = None) -> Response:
        """List media files for a page."""
        page = get_object_or_404(MemorialPage, slug=page_slug)
        permission = CanAccessMemorialPage()
        if not permission.has_object_permission(request, self, page):
            return Response(
                {"success": False, "error": "Not found.", "code": "NOT_FOUND"},
                status=status.HTTP_404_NOT_FOUND,
            )
        if is_privileged(request, page):
            files = page.media_files.exclude(media_type__in=NON_GALLERY_TYPES)
        else:
            files = guest_media_files(page)
        return success(
            MediaFileSerializer(files, many=True, context={"request": request}).data
        )

    def create(self, request: Request, page_slug: str | None = None) -> Response:
        """Upload a new media file."""
        page = self._get_page(page_slug, request)
        upload = MediaUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        data = upload.validated_data
        file_obj = data["file"]
        if data["media_type"] == MediaType.VIDEO and not request.user.is_admin:
            raise ValidationError({"file": "Videos can't be added here. Allowed: JPEG, PNG, WebP."})
        original_name = os.path.basename(file_obj.name)[:255]
        file_obj = prepared_or_400(file_obj, data["mime_type"])

        with transaction.atomic():
            # Serialize concurrent uploads to one page so the limit check holds.
            page = lock_page_or_404(pk=page.pk)
            check_upload_allowed(request.user, page, file_obj.size)
            order = 0
            if data["is_primary_portrait"]:
                # The main photo lives outside the gallery: a new one replaces the old.
                for old in page.media_files.filter(is_primary_portrait=True):
                    old.soft_delete()
            elif data["media_type"] == MediaType.PHOTO:
                limit = settings.MAX_GALLERY_PHOTOS
                gallery = page.media_files.filter(media_type=MediaType.PHOTO)
                if gallery.count() >= limit:
                    raise ValidationError(
                        {"file": f"The gallery is full: up to {limit} photos per memorial."}
                    )
                # A new photo goes last, as in the form's preview.
                last = gallery.aggregate(last=Max("order"))["last"]
                order = 0 if last is None else last + 1
            media = MediaFile.objects.create(
                page=page,
                uploaded_by=request.user,
                file=file_obj,
                original_filename=original_name,
                file_size=file_obj.size,
                mime_type=data["mime_type"],
                media_type=data["media_type"],
                is_primary_portrait=data["is_primary_portrait"],
                caption=data["caption"],
                alt_text=data["alt_text"],
                order=order,
            )
            page.register_edit(by_admin=request.user.is_admin)
        return success(
            MediaFileSerializer(media, context={"request": request}).data,
            status_code=status.HTTP_201_CREATED,
        )

    def partial_update(self, request: Request, page_slug: str | None = None, pk=None) -> Response:
        """Change a caption. Like any owner edit, it reaches guests only after review."""
        page = self._get_page(page_slug, request)
        media = get_object_or_404(
            MediaFile.objects.exclude(media_type__in=NON_GALLERY_TYPES), id=pk, page=page
        )
        serializer = MediaCaptionSerializer(media, data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data["caption"] != media.caption:
            with transaction.atomic():
                # Fresh state: an approval that has just landed must send this edit to review.
                page = lock_page_or_404(pk=page.pk)
                serializer.save()
                page.register_edit(by_admin=request.user.is_admin)
        return success(MediaFileSerializer(media, context={"request": request}).data)

    def destroy(self, request: Request, page_slug: str | None = None, pk=None) -> Response:
        """Delete a media file."""
        page = self._get_page(page_slug, request)
        media = get_object_or_404(
            MediaFile.objects.exclude(media_type__in=NON_GALLERY_TYPES), id=pk, page=page
        )
        with transaction.atomic():
            page = lock_page_or_404(pk=page.pk)
            media.soft_delete()
            page.register_edit(by_admin=request.user.is_admin)
        return success(None, status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _check_page_limits(user: User) -> None:
    """Limit unpaid drafts and new pages per day. Call it inside the creating transaction."""
    User.objects.select_for_update().get(pk=user.pk)  # parallel requests take turns
    drafts = MemorialPage.objects.filter(
        owner=user, is_paid=False, published_snapshot__isnull=True
    ).count()
    if drafts >= settings.MAX_UNPAID_DRAFTS:
        raise ValidationError(
            f"You already have {drafts} unpaid memorials. Finish or delete one to start another."
        )
    since = timezone.now() - timedelta(days=1)
    recent = MemorialPage.all_objects.filter(owner=user, created_at__gte=since).count()
    if recent >= settings.MAX_NEW_PAGES_PER_DAY:
        raise ValidationError("Too many new memorials today. Please try again tomorrow.")


def record_qr_scan(request: Request, qr: QRCode) -> None:
    """Count a scan and keep an anonymous-ish scan log entry."""
    qr.record_scan()
    QRScanLog.objects.create(
        qr_code=qr,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
        referrer=request.META.get("HTTP_REFERER", "")[:200],
    )


def lock_page_or_404(**lookup) -> MemorialPage:
    """MemorialPage.lock() for views. Call it inside a transaction."""
    page = MemorialPage.lock(**lookup)
    if page is None:
        raise NotFound("Page not found.")
    return page


def _with_list_relations(qs: QuerySet) -> QuerySet:
    """Avoid N+1 in list serializers: join owner and source photo, prefetch portraits, payments."""
    return qs.select_related("owner", "animation_source").prefetch_related(
        "payments",
        Prefetch(
            "media_files",
            queryset=MediaFile.objects.filter(
                media_type="portrait", is_primary_portrait=True
            ),
            to_attr="primary_portrait_files",
        )
    )
