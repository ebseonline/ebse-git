"""Payment rules: the platform fee, and paying for / refunding an order.

- The fee is the newest PlatformFee row (set in Django Admin); never hard-coded.
- Only the order's customer pays, only while it is awaiting payment.
- Test mode only (owner decision 7): the customer picks the outcome, no money moves.
- A refund happens when a paid order is cancelled (by either side before work starts, or by staff).
"""

import logging

from django.db import transaction
from django.utils import timezone
from rest_framework import status

from apps.core.exceptions import DomainError, InvalidStatusTransition

from .models import Payment, PlatformFee
from .providers import get_provider

logger = logging.getLogger(__name__)


def current_platform_fee():
    fee = PlatformFee.objects.order_by("-created_at").first()
    if fee is None:
        logger.error("No PlatformFee configured; orders cannot be placed.")
        raise DomainError(
            "Ordering is temporarily unavailable. Please try again later.",
            code="ordering_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return fee.amount


@transaction.atomic
def pay_in_test_mode(order, user, *, succeed):
    """Start a payment and record the outcome the customer chose on the test page.

    Returns the Payment. A failed payment (chosen, or because an item sold out meanwhile) leaves
    the order awaiting payment so the customer can try again.
    """
    from apps.orders import services as orders  # orders imports this module

    order = orders.lock(order)
    if order.customer_id != user.pk:
        raise DomainError("This order isn't yours.", code="not_owner", status_code=status.HTTP_404_NOT_FOUND)
    if order.status != order.Status.AWAITING_PAYMENT:
        raise InvalidStatusTransition("This order isn't waiting for payment.")

    provider = get_provider()
    if not provider.is_test:
        raise DomainError("Test payments are switched off.", code="test_payments_disabled")

    payment = Payment.objects.create(order=order, provider=provider.name, amount=order.total)
    payment.provider_reference = provider.start(payment)
    payment.payload = {"test_outcome": "success" if succeed else "failure"}

    if not succeed:
        _fail(payment, "The test payment was declined.")
        return payment

    try:
        with transaction.atomic():
            payment.status = Payment.Status.SUCCEEDED
            payment.completed_at = timezone.now()
            payment.save()
            orders.mark_paid(order, payment)
    except DomainError as error:  # e.g. an item sold out since checkout
        _fail(payment, error.message)
    return payment


def _fail(payment, reason):
    payment.status = Payment.Status.FAILED
    payment.failure_reason = reason[:300]
    payment.completed_at = timezone.now()
    payment.save()


def refund(order):
    """Refund the order's successful payment, if any. Called inside the cancelling transaction."""
    payment = order.payments.select_for_update().filter(status=Payment.Status.SUCCEEDED).first()
    if payment is None:
        return None
    payment.payload = {**payment.payload, "refund": get_provider().refund(payment)}
    payment.status = Payment.Status.REFUNDED
    payment.refunded_at = timezone.now()
    payment.save(update_fields=["payload", "status", "refunded_at", "updated_at"])
    return payment
