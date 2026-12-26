"""Refunds and disputes that an administrator has to decide on. Pages are never hidden by themselves."""
from __future__ import annotations

from apps.pages.models import MemorialPage

from .models import PaymentStatus

# Stripe dispute statuses that ended in our favour
DISPUTE_CLOSED_WELL = frozenset({"won", "warning_closed", "prevented"})
DISPUTE_FINAL = DISPUTE_CLOSED_WELL | {"lost"}


def payment_issue(page: MemorialPage) -> str | None:
    """"disputed", "dispute_lost", "refunded" or None for a paid page.

    A refunded duplicate is not an issue: the page still has a payment that went through.
    """
    if not page.is_paid:
        return None
    payments = list(page.payments.all())
    disputes = {p.dispute_status for p in payments} - DISPUTE_CLOSED_WELL - {""}
    if disputes:
        return "dispute_lost" if disputes == {"lost"} else "disputed"
    statuses = {p.status for p in payments}
    if PaymentStatus.REFUNDED in statuses and PaymentStatus.PAID not in statuses:
        return "refunded"
    return None
