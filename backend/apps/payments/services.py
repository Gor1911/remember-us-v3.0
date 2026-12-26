"""Webhook event handling (idempotent); queues the confirmation email."""
from __future__ import annotations

import logging
from typing import Any

import stripe
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit.utils import log_action
from apps.notifications.services import queue_email
from apps.pages.models import AnimationStatus, MemorialPage, PageState

from .issues import DISPUTE_FINAL
from .models import Payment, PaymentStatus

logger = logging.getLogger(__name__)


def _mark_paid(payment: Payment, session: dict[str, Any]) -> bool:
    """Apply a successful payment. Returns False when it was already processed.

    A second payment for a page that is already paid (two checkout tabs paid within
    seconds) does not touch the page: it is refunded at Stripe right away.
    """
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related("page", "user").get(
            pk=payment.pk
        )
        if payment.status in (PaymentStatus.PAID, PaymentStatus.REFUNDED):
            return False  # a repeated event must not undo a refund
        payment.status = PaymentStatus.PAID
        payment.stripe_payment_intent_id = str(session.get("payment_intent") or "")
        if session.get("amount_total"):
            payment.amount_cents = int(session["amount_total"])
        payment.save()
        page = MemorialPage.all_objects.select_for_update().get(pk=payment.page_id)
        payment.page = page
        already_paid = page.is_paid
        if not already_paid:
            page.is_paid = True
            page.package_type = payment.package
            page.paid_at = timezone.now()
            if payment.package == "premium" and page.portrait_animation_status in (
                AnimationStatus.NONE,
            ):
                page.portrait_animation_status = AnimationStatus.PENDING
            if page.state == PageState.DRAFT:
                page.state = PageState.MODERATION
            page.save()
        log_action(
            None,
            "payment.paid",
            payment,
            package=payment.package,
            amount_cents=payment.amount_cents,
            currency=payment.currency,
            page_id=str(page.pk),
            duplicate_payment=already_paid,
        )
    if already_paid:
        _refund_duplicate(payment)
    else:
        queue_email("payment_confirmed", payment.pk)
    return True


def _refund_duplicate(payment: Payment) -> None:
    """Refund a second payment for an already paid page. Failures are logged for a manual refund."""
    if not payment.stripe_payment_intent_id:
        logger.error("Duplicate payment %s has no payment intent: refund it by hand", payment.pk)
        return
    try:
        stripe.Refund.create(
            api_key=settings.STRIPE_SECRET_KEY,
            payment_intent=payment.stripe_payment_intent_id,
            reason="duplicate",
            idempotency_key=f"duplicate-refund-{payment.pk}",
        )
    except stripe.StripeError:
        logger.exception("Duplicate payment %s could not be refunded: refund it by hand", payment.pk)
        return
    _set_status(payment, PaymentStatus.REFUNDED, "payment.duplicate_refunded", {PaymentStatus.PAID})


def close_open_checkouts(page: Any) -> bool:
    """Close this page's unpaid Stripe Checkout sessions before a new one is created.

    Returns True when one of them is already completed (its payment is on the way and
    the webhook has not arrived yet): the caller must not start another checkout.
    Raises ``stripe.StripeError`` when Stripe cannot be asked; the caller then refuses too.
    """
    for payment in Payment.objects.filter(page=page, status=PaymentStatus.PENDING):
        session = stripe.checkout.Session.retrieve(
            payment.stripe_session_id, api_key=settings.STRIPE_SECRET_KEY
        )
        status = session.get("status")
        if status == "complete":
            return True
        if status == "open":
            stripe.checkout.Session.expire(
                payment.stripe_session_id, api_key=settings.STRIPE_SECRET_KEY
            )
        _set_status(payment, PaymentStatus.EXPIRED, "payment.expired", {PaymentStatus.PENDING})
    return False


def _set_status(payment: Payment, new_status: str, action: str, allowed_from: set[str]) -> None:
    """Move a payment to `new_status` if its current status allows it, and audit it."""
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status == new_status or payment.status not in allowed_from:
            return
        payment.status = new_status
        payment.save(update_fields=["status", "updated_at"])
        log_action(None, action, payment, package=payment.package, page_id=str(payment.page_id))


def _record_dispute(dispute: dict[str, Any]) -> None:
    """Remember the state of a dispute for the administrators. Events may arrive out of order."""
    intent, new_status = dispute.get("payment_intent"), str(dispute.get("status") or "")[:40]
    if not intent or not new_status:
        return
    with transaction.atomic():
        payment = (
            Payment.objects.select_for_update().filter(stripe_payment_intent_id=intent).first()
        )
        if payment is None or payment.dispute_status in DISPUTE_FINAL | {new_status}:
            return
        payment.dispute_status = new_status
        payment.save(update_fields=["dispute_status", "updated_at"])
        log_action(
            None, "payment.dispute", payment, status=new_status, page_id=str(payment.page_id)
        )


def _wrong_mode(event: dict[str, Any]) -> bool:
    """True for a test event on a live key, or the other way round."""
    if "livemode" not in event:
        return False
    live_key = settings.STRIPE_SECRET_KEY.startswith(("sk_live_", "rk_live_"))
    return bool(event["livemode"]) != live_key


def handle_event(event: dict[str, Any]) -> None:
    """Dispatch a verified Stripe event. Unknown events and unknown sessions are ignored."""
    event_type = event.get("type", "")
    obj = (event.get("data") or {}).get("object") or {}

    if _wrong_mode(event):
        logger.warning("Stripe event %s ignored: its mode does not match the key", event.get("id"))
        return

    if event_type.startswith("charge.dispute."):
        _record_dispute(obj)
        return

    if event_type == "charge.refunded":
        intent = obj.get("payment_intent")
        if not intent or obj.get("refunded") is False:
            return
        payment = Payment.objects.filter(stripe_payment_intent_id=intent).first()
        if payment:
            _set_status(payment, PaymentStatus.REFUNDED, "payment.refunded", {PaymentStatus.PAID})
        return

    if not event_type.startswith("checkout.session."):
        return
    payment = Payment.objects.filter(stripe_session_id=obj.get("id", "")).first()
    if payment is None:
        return

    if event_type in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        if obj.get("payment_status") == "paid":
            _mark_paid(payment, obj)
    elif event_type == "checkout.session.async_payment_failed":
        _set_status(payment, PaymentStatus.FAILED, "payment.failed", {PaymentStatus.PENDING})
    elif event_type == "checkout.session.expired":
        _set_status(payment, PaymentStatus.EXPIRED, "payment.expired", {PaymentStatus.PENDING})
