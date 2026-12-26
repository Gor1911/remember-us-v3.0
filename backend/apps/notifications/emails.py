"""Transactional emails: one builder per kind.

A builder gets only an object id and reads the current state when the email is sent. It returns
None when the email no longer makes sense (page deleted, state changed since). Emails name
the person but never carry the memorial link, its content or the moderator's note: the page
address is a secret and mail gets forwarded.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.pages.models import AnimationStatus, MemorialPage, PageState
from apps.payments.models import Payment
from apps.payments.plans import PLANS
from apps.users.models import User


@dataclass(frozen=True)
class Email:
    """Content of one email; rendered as plain text and as HTML from the same parts."""

    to: str
    subject: str
    heading: str
    paragraphs: tuple[str, ...]
    button_label: str
    button_url: str
    footnote: str = ""

    def message(self) -> EmailMultiAlternatives:
        """Build the message with a text body and an HTML alternative."""
        parts = [*self.paragraphs, f"{self.button_label}:\n{self.button_url}"]
        if self.footnote:
            parts.append(self.footnote)
        text = "\n\n".join([*parts, "Empire of Legacy"])
        message = EmailMultiAlternatives(
            self.subject, text, settings.DEFAULT_FROM_EMAIL, [self.to]
        )
        message.attach_alternative(
            render_to_string(
                "notifications/email.html",
                {"email": self, "logo_url": _frontend("/images/brand/emblem-email.png")},
            ),
            "text/html",
        )
        return message


def _frontend(path: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}"


def _page(page_id: str, **filters: object) -> MemorialPage | None:
    """The page, unless it is deleted, hidden, or its owner's account is closed."""
    return (
        MemorialPage.objects.select_related("owner")
        .filter(
            pk=page_id,
            hidden_at__isnull=True,
            owner__is_active=True,
            owner__is_deleted=False,
            **filters,
        )
        .first()
    )


def _password_reset(user_id: str) -> Email | None:
    user = User.objects.filter(pk=user_id, is_active=True, is_deleted=False).first()
    if user is None:
        return None
    # The token is made here, so it never passes through the message broker.
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return Email(
        to=user.email,
        subject="Reset your Empire of Legacy password",
        heading="Choose a new password",
        paragraphs=("We received a request to reset your Empire of Legacy password.",),
        button_label="Choose a new password",
        button_url=_frontend(f"/reset-password#uid={uid}&token={token}"),  # after #: never sent to a server
        footnote="If you did not request this, you can ignore this email.",
    )


def _payment_confirmed(payment_id: str) -> Email | None:
    payment = Payment.objects.select_related("user").filter(pk=payment_id).first()
    if payment is None:
        return None
    plan = PLANS.get(payment.package)
    return Email(
        to=payment.user.email,
        subject="Your Empire of Legacy payment is confirmed",
        heading="Thank you",
        paragraphs=(
            f"We received your one-time payment for the {plan.name if plan else payment.package} "
            f"package (${payment.amount_cents / 100:.2f}).",
            "Your memorial has been submitted for review. We will email you once it is approved.",
            "There are no renewals, and you can download a full archive at any time.",
        ),
        button_label="Open your dashboard",
        button_url=_frontend("/dashboard"),
    )


def _page_approved(page_id: str) -> Email | None:
    page = _page(page_id, state=PageState.ACTIVE)
    if page is None:
        return None
    return Email(
        to=page.owner.email,
        subject="Your memorial is approved",
        heading="Your memorial is ready to share",
        paragraphs=(
            f"The memorial for {page.full_name} has been approved.",
            "Its private link and QR code are in your dashboard. "
            "Anyone who has them can open the memorial, so share them only with people you trust.",
        ),
        button_label="Open your dashboard",
        button_url=_frontend("/dashboard"),
    )


def _edit_approved(page_id: str) -> Email | None:
    page = _page(page_id, state=PageState.ACTIVE)
    if page is None:
        return None
    return Email(
        to=page.owner.email,
        subject="Your changes are live",
        heading="Your changes are live",
        paragraphs=(
            f"We reviewed your changes to the memorial for {page.full_name}. "
            "Guests now see the new version. The link and QR code are the same.",
        ),
        button_label="Open your dashboard",
        button_url=_frontend("/dashboard"),
    )


def _changes_requested(page_id: str) -> Email | None:
    page = _page(page_id, state=PageState.DRAFT)
    if page is None:
        return None
    paragraphs = [
        f"We reviewed the memorial for {page.full_name}, and it needs a few changes "
        "before we can approve it."
    ]
    if page.moderation_note:
        paragraphs.append("You will find our note in your dashboard.")
    if page.has_published_version:
        paragraphs.append("Meanwhile, guests keep seeing the last approved version.")
    paragraphs.append(
        "When you are ready, send it for review again."
        + (" There is nothing more to pay." if page.is_paid else "")
    )
    return Email(
        to=page.owner.email,
        subject="Your memorial needs a few changes",
        heading="A few changes are needed",
        paragraphs=tuple(paragraphs),
        button_label="Open your dashboard",
        button_url=_frontend("/dashboard"),
    )


def _portrait_ready(page_id: str) -> Email | None:
    page = _page(page_id, portrait_animation_status=AnimationStatus.DONE)
    if page is None:
        return None
    return Email(
        to=page.owner.email,
        subject="Your Living Portrait is ready",
        heading="The Living Portrait is ready",
        paragraphs=(
            f"We have finished the Living Portrait of {page.full_name} "
            "and added it to the memorial.",
        ),
        button_label="Open your dashboard",
        button_url=_frontend("/dashboard"),
    )


BUILDERS: dict[str, Callable[[str], Email | None]] = {
    "password_reset": _password_reset,
    "payment_confirmed": _payment_confirmed,
    "page_approved": _page_approved,
    "edit_approved": _edit_approved,
    "changes_requested": _changes_requested,
    "portrait_ready": _portrait_ready,
}
