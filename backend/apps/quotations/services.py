"""Quotation rules.

- Only approved creators who are accepting orders can quote, on a request they may see.
- One quotation per creator per request; no counter-offers or revisions (owner decision).
- Lines: base / customisation / travel / delivery / other; the total is their sum.
- The customer accepts or declines. Accepting closes the request and every other waiting
  quotation. Orders and payment come in a later phase.
- Every step is also posted in the customer-creator conversation, and the other side is emailed.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status

from apps.catalog.services import require_approved_creator
from apps.core.exceptions import DomainError, InvalidStatusTransition
from apps.core.notifications import notify
from apps.messaging import services as messaging
from apps.messaging.models import Message
from apps.requirements.models import Requirement
from apps.requirements.selectors import can_creator_view

from .models import DEFAULT_VALID_DAYS, MAX_LINES, MAX_VALID_DAYS, Quotation, QuotationLine

Status = Quotation.Status


def _error(field, message):
    return DomainError("Please correct the errors below.", code="validation_error", errors={field: [message]})


def _rupees(amount):
    return f"₹{amount:,.2f}".replace(".00", "")


@transaction.atomic
def send_quotation(profile, requirement, *, lines, message="", valid_days=DEFAULT_VALID_DAYS):
    require_approved_creator(profile)
    if not profile.is_accepting_orders:
        raise DomainError(
            "Turn on “Accepting orders” in your creator dashboard to send quotations.",
            code="not_accepting_orders",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if not can_creator_view(profile, requirement):
        raise DomainError("This request isn't available.", code="not_found", status_code=status.HTTP_404_NOT_FOUND)
    if not requirement.is_open:
        raise InvalidStatusTransition("This request is no longer open for quotations.")
    if requirement.quotations.filter(creator=profile).exists():
        raise DomainError(
            "You have already sent a quotation for this request.",
            code="already_quoted",
            status_code=status.HTTP_409_CONFLICT,
        )

    if not lines:
        raise _error("lines", "Add at least one price line.")
    if len(lines) > MAX_LINES:
        raise _error("lines", f"A quotation can have up to {MAX_LINES} lines.")
    total = sum((Decimal(line["amount"]) for line in lines), Decimal("0"))
    if total <= 0:
        raise _error("lines", "The total must be more than ₹0.")
    if not 1 <= valid_days <= MAX_VALID_DAYS:
        raise _error("valid_days", f"Choose between 1 and {MAX_VALID_DAYS} days.")

    try:
        with transaction.atomic():
            quotation = Quotation.objects.create(
                requirement=requirement,
                creator=profile,
                message=(message or "").strip(),
                total=total,
                valid_until=timezone.now() + timedelta(days=valid_days),
            )
    except IntegrityError:
        raise DomainError(
            "You have already sent a quotation for this request.",
            code="already_quoted",
            status_code=status.HTTP_409_CONFLICT,
        )
    QuotationLine.objects.bulk_create(
        QuotationLine(
            quotation=quotation,
            kind=line["kind"],
            description=(line.get("description") or "").strip(),
            amount=line["amount"],
            sort_order=position,
        )
        for position, line in enumerate(lines)
    )

    messaging.post_event(
        requirement.customer,
        profile,
        profile.user,
        Message.Kind.QUOTATION,
        f"Quotation for “{requirement.title}”: {_rupees(total)}",
        requirement=requirement,
        quotation=quotation,
    )
    notify(
        requirement.customer,
        subject=f"New quotation for {requirement.title}",
        lines=[
            f"{profile.display_name} sent you a quotation of {_rupees(total)} for “{requirement.title}”.",
            f"It is valid for {valid_days} day{'s' if valid_days != 1 else ''}.",
        ],
        path=f"/needs/{requirement.pk}",
    )
    return quotation


def _locked(quotation):
    return Quotation.objects.select_for_update().select_related("requirement", "creator__user").get(pk=quotation.pk)


def _require_customer(quotation, user):
    if quotation.requirement.customer_id != user.pk:
        raise DomainError("This quotation isn't for you.", code="not_owner", status_code=status.HTTP_404_NOT_FOUND)


def _require_waiting(quotation):
    if quotation.status != Status.SENT:
        raise InvalidStatusTransition("This quotation is no longer waiting for an answer.")
    if quotation.is_expired:
        raise InvalidStatusTransition("This quotation has expired.")


@transaction.atomic
def accept(quotation, user):
    requirement = Requirement.objects.select_for_update().get(pk=quotation.requirement_id)
    quotation = _locked(quotation)
    _require_customer(quotation, user)
    _require_waiting(quotation)
    if not requirement.is_open:
        raise InvalidStatusTransition("This request is no longer open.")

    now = timezone.now()
    quotation.status = Status.ACCEPTED
    quotation.responded_at = now
    quotation.save(update_fields=["status", "responded_at", "updated_at"])
    requirement.quotations.filter(status=Status.SENT).exclude(pk=quotation.pk).update(
        status=Status.CLOSED, responded_at=now
    )
    requirement.status = Requirement.Status.ACCEPTED
    requirement.closed_at = now
    requirement.save(update_fields=["status", "closed_at", "updated_at"])

    messaging.post_event(
        requirement.customer,
        quotation.creator,
        user,
        Message.Kind.QUOTATION_ACCEPTED,
        f"Quotation accepted: {_rupees(quotation.total)} for “{requirement.title}”",
        requirement=requirement,
        quotation=quotation,
    )
    notify(
        quotation.creator.user,
        subject=f"Your quotation for {requirement.title} was accepted",
        lines=[
            f"The customer accepted your quotation of {_rupees(quotation.total)} for “{requirement.title}”.",
            "Use EBSE messages to agree the next steps with them.",
        ],
        path="/messages",
    )
    return quotation


@transaction.atomic
def decline(quotation, user):
    quotation = _locked(quotation)
    _require_customer(quotation, user)
    _require_waiting(quotation)
    quotation.status = Status.DECLINED
    quotation.responded_at = timezone.now()
    quotation.save(update_fields=["status", "responded_at", "updated_at"])
    messaging.post_event(
        quotation.requirement.customer,
        quotation.creator,
        user,
        Message.Kind.QUOTATION_DECLINED,
        f"Quotation declined for “{quotation.requirement.title}”",
        requirement=quotation.requirement,
        quotation=quotation,
    )
    return quotation


@transaction.atomic
def withdraw(quotation, profile):
    quotation = _locked(quotation)
    if quotation.creator_id != getattr(profile, "pk", None):
        raise DomainError("This quotation isn't yours.", code="not_owner", status_code=status.HTTP_404_NOT_FOUND)
    if quotation.status != Status.SENT:
        raise InvalidStatusTransition("Only a quotation that is still waiting can be withdrawn.")
    quotation.status = Status.WITHDRAWN
    quotation.responded_at = timezone.now()
    quotation.save(update_fields=["status", "responded_at", "updated_at"])
    messaging.post_event(
        quotation.requirement.customer,
        quotation.creator,
        profile.user,
        Message.Kind.QUOTATION_WITHDRAWN,
        f"Quotation withdrawn for “{quotation.requirement.title}”",
        requirement=quotation.requirement,
        quotation=quotation,
    )
    return quotation
