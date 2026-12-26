"""Memorial page models with DRAFT → MODERATION → ACTIVE state machine."""
from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction

from apps.core.models import BaseModel


class PageState(models.TextChoices):
    """Memorial page lifecycle states."""

    DRAFT = "draft", "Draft"
    MODERATION = "moderation", "On Moderation"
    ACTIVE = "active", "Active"


class PackageType(models.TextChoices):
    """Paid package a page was purchased with."""

    NONE = "", "None"
    STANDARD = "standard", "Standard"
    PREMIUM = "premium", "Premium"


class AnimationStatus(models.TextChoices):
    """Living Portrait production status (manual workflow)."""

    NONE = "none", "Not applicable"
    PENDING = "pending", "Pending"
    PROCESSING = "processing", "Processing"
    DONE = "done", "Done"
    FAILED = "failed", "Failed"


# Statuses in which the owner may still change the photo to animate.
ANIMATION_SOURCE_EDITABLE: tuple[str, ...] = (AnimationStatus.NONE, AnimationStatus.PENDING)


class PageType(models.TextChoices):
    """Page template type — affects design palette."""

    CIVILIAN = "civilian", "Civilian"
    MILITARY = "military", "Military"


class MemorialPage(BaseModel):
    """A closed memorial page accessible only via hashed slug."""

    slug = models.CharField(
        max_length=30,
        unique=True,
        db_index=True,
        help_text="Hashed URL path (e.g. sh2-98x-z1). Never expose numeric IDs.",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owned_pages",
    )
    state = models.CharField(
        max_length=20,
        choices=PageState.choices,
        default=PageState.DRAFT,
        db_index=True,
    )
    page_type = models.CharField(
        max_length=20,
        choices=PageType.choices,
        default=PageType.CIVILIAN,
    )

    # Subject info
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    birth_date = models.DateField(null=True, blank=True)
    death_date = models.DateField(null=True, blank=True)
    biography = models.TextField(blank=True)

    # Military-specific
    military_rank = models.CharField(max_length=100, blank=True)
    military_branch = models.CharField(max_length=100, blank=True)
    service_start = models.DateField(null=True, blank=True)
    service_end = models.DateField(null=True, blank=True)

    # Living Portrait AI
    portrait_animated_url = models.URLField(blank=True)
    portrait_animation_status = models.CharField(
        max_length=20,
        default=AnimationStatus.NONE,
        choices=AnimationStatus.choices,
    )
    animation_source = models.ForeignKey(
        "media.MediaFile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text=(
            "Photo the family chose for the Living Portrait. Empty (or deleted) means the "
            "main photo; see effective_animation_source()."
        ),
    )

    # Payment (one-time, before moderation)
    is_paid = models.BooleanField(default=False, db_index=True)
    package_type = models.CharField(
        max_length=20, choices=PackageType.choices, blank=True, default=PackageType.NONE
    )
    paid_at = models.DateTimeField(null=True, blank=True)

    # Takedown (admin)
    hidden_at = models.DateTimeField(null=True, blank=True)
    hidden_reason = models.TextField(blank=True)

    # Moderation
    moderation_note = models.TextField(blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_pages",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    published_snapshot = models.JSONField(
        null=True,
        blank=True,
        editable=False,
        help_text=(
            "Last admin-approved content (see apps.pages.snapshot). Guests see it "
            "while a newer owner edit is in review."
        ),
    )

    content_version = models.PositiveIntegerField(
        default=0,
        editable=False,
        help_text="Grows with every content edit. An approval names the version that was reviewed.",
    )
    purged_at = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        help_text="When a deleted page kept for its payments lost its content (purge_deleted).",
    )

    class Meta:
        verbose_name = "Memorial Page"
        verbose_name_plural = "Memorial Pages"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name} [{self.state}] /{self.slug}"

    def save(self, *args, **kwargs) -> None:
        """Save the page, auto-generating a unique hashed slug when blank.

        Covers every creation path (API, Django admin, shell). Retries on the
        rare unique-index collision between slug check and insert.
        """
        if self.slug:
            super().save(*args, **kwargs)
            return

        from apps.qr.utils import generate_unique_slug

        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = {*update_fields, "slug"}

        for attempt in range(5):
            self.slug = generate_unique_slug()
            try:
                with transaction.atomic():
                    super().save(*args, **kwargs)
                return
            except IntegrityError:
                self.slug = ""
                if attempt == 4:
                    raise

    # --- Living Portrait source ---

    @property
    def animation_source_editable(self) -> bool:
        """The owner may change the source photo only until production has started."""
        return self.portrait_animation_status in ANIMATION_SOURCE_EDITABLE

    def effective_animation_source(self):
        """The photo to animate: the chosen one while it exists, else the main photo (or None)."""
        from apps.media.models import MediaFile, MediaType

        chosen = self.animation_source
        if chosen is not None and not chosen.is_deleted and chosen.page_id == self.pk:
            return chosen
        return MediaFile.objects.filter(
            page=self, media_type=MediaType.PORTRAIT, is_primary_portrait=True
        ).first()

    # --- State machine transitions ---

    def submit_for_moderation(self) -> None:
        """Move DRAFT → MODERATION. Owner action."""
        if self.state != PageState.DRAFT:
            raise ValidationError(
                f"Cannot submit: page is '{self.state}', expected 'draft'."
            )
        self.state = PageState.MODERATION
        self.save(update_fields=["state", "updated_at"])

    def approve(self, admin_user) -> None:
        """Move MODERATION → ACTIVE and store the approved content as the guest snapshot.

        Admin-only action.
        """
        from apps.users.models import UserRole

        if admin_user.role != UserRole.ADMIN:
            raise ValidationError("Only admins can approve pages.")
        if self.state != PageState.MODERATION:
            raise ValidationError(
                f"Cannot approve: page is '{self.state}', expected 'moderation'."
            )
        from django.utils import timezone

        with transaction.atomic():
            self.state = PageState.ACTIVE
            self.approved_by = admin_user
            self.approved_at = timezone.now()
            self.published_snapshot = self.build_published_snapshot()
            self.save(
                update_fields=[
                    "state", "approved_by", "approved_at", "published_snapshot", "updated_at",
                ]
            )

    def reject(self, admin_user, note: str = "") -> None:
        """Move MODERATION → DRAFT with a note.

        The published snapshot is kept: a rejected edit of a live memorial does not
        take the last approved version away from guests.
        """
        from apps.users.models import UserRole

        if admin_user.role != UserRole.ADMIN:
            raise ValidationError("Only admins can reject pages.")
        if self.state != PageState.MODERATION:
            raise ValidationError(
                f"Cannot reject: page is '{self.state}', expected 'moderation'."
            )
        self.state = PageState.DRAFT
        self.moderation_note = note
        self.save(update_fields=["state", "moderation_note", "updated_at"])

    @classmethod
    def lock(cls, **lookup) -> MemorialPage | None:
        """The current row, locked until the transaction ends (None when there is no such page).

        Everything that decides by the page's state or changes its content starts here: a copy
        read earlier may be out of date.
        """
        return cls.objects.select_for_update().filter(**lookup).first()

    def register_edit(self, *, by_admin: bool) -> None:
        """React to a content edit. Call it on a locked page, after the edit is stored.

        An owner's edit sends an ACTIVE page back to MODERATION; guests keep seeing
        ``published_snapshot`` until it is approved. An admin's edit of an ACTIVE page is approved
        by definition, so the snapshot is refreshed to include it.
        """
        self.content_version += 1
        fields = ["content_version", "updated_at"]
        if self.state == PageState.ACTIVE:
            if by_admin:
                self.published_snapshot = self.build_published_snapshot()
                fields.append("published_snapshot")
            else:
                self.state = PageState.MODERATION
                fields.append("state")
        self.save(update_fields=fields)

    def hide(self, reason: str) -> None:
        """Take the page down (admin takedown). Hidden pages 404 for everyone but owner/admin."""
        from django.utils import timezone

        self.hidden_at = timezone.now()
        self.hidden_reason = reason
        self.save(update_fields=["hidden_at", "hidden_reason", "updated_at"])

    def unhide(self) -> None:
        """Lift a takedown."""
        self.hidden_at = None
        self.hidden_reason = ""
        self.save(update_fields=["hidden_at", "hidden_reason", "updated_at"])

    # --- Published snapshot ---

    def build_published_snapshot(self) -> dict:
        """Snapshot of the current guest-visible content (non-deleted rows only)."""
        from django.utils import timezone

        from apps.media.models import MediaFile

        from .snapshot import SNAPSHOT_MEDIA_EXCLUDED_TYPES, build_snapshot

        captions = dict(
            MediaFile.objects.filter(page=self)
            .exclude(media_type__in=SNAPSHOT_MEDIA_EXCLUDED_TYPES)
            .values_list("id", "caption")
        )
        return build_snapshot(
            self,
            TimelineEntry.objects.filter(page=self),
            MilitaryAward.objects.filter(page=self),
            captions.keys(),
            captured_at=timezone.now(),
            media_captions=captions,
        )

    # --- Helpers ---

    @property
    def is_hidden(self) -> bool:
        """True when an admin has taken the page down."""
        return self.hidden_at is not None

    @property
    def is_publicly_visible(self) -> bool:
        """ACTIVE, not hidden, not deleted: guests see the live record."""
        return self.state == PageState.ACTIVE and not self.is_hidden and not self.is_deleted

    @property
    def has_published_version(self) -> bool:
        """True once an admin has approved the page at least once (snapshot exists)."""
        return self.published_snapshot is not None

    @property
    def has_guest_version(self) -> bool:
        """True when guests may open the page (live or last approved version).

        Not hidden, not deleted, and either ACTIVE (live content) or carrying a
        published snapshot (an edit in review or a rejected edit). Use this for
        every guest gate.
        """
        if self.is_hidden or self.is_deleted:
            return False
        return self.state == PageState.ACTIVE or self.has_published_version

    @property
    def serves_snapshot_to_guests(self) -> bool:
        """True when guests must get ``published_snapshot`` instead of live fields."""
        return self.has_guest_version and self.state != PageState.ACTIVE

    @property
    def is_active(self) -> bool:
        """Check if page is publicly accessible."""
        return self.state == PageState.ACTIVE

    @property
    def full_name(self) -> str:
        """Return subject's full name."""
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def memorial_url(self) -> str:
        """Return frontend URL for this memorial."""
        from django.conf import settings as django_settings

        return f"{django_settings.FRONTEND_URL}/{self.slug}"


class TimelineEntry(BaseModel):
    """A single entry in the Bento-Timeline biography block."""

    page = models.ForeignKey(
        MemorialPage,
        on_delete=models.CASCADE,
        related_name="timeline_entries",
    )
    year = models.IntegerField()
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "Timeline Entry"
        verbose_name_plural = "Timeline Entries"
        ordering = ["year", "order"]

    def __str__(self) -> str:
        return f"{self.page.full_name} — {self.year}: {self.title}"


class MilitaryAward(BaseModel):
    """Military award/medal for 3D Three.js rendering."""

    page = models.ForeignKey(
        MemorialPage,
        on_delete=models.CASCADE,
        related_name="military_awards",
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    awarded_date = models.DateField(null=True, blank=True)
    model_3d_url = models.URLField(blank=True, help_text="GLB/GLTF file for Three.js")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "Military Award"
        verbose_name_plural = "Military Awards"
        ordering = ["order"]

    def __str__(self) -> str:
        return f"{self.name} — {self.page.full_name}"
