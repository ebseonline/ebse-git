"""Rules for "I Need…" requests (customer side).

- Posting needs a verified email.
- An open request is seen by relevant approved creators (see selectors.py).
- A request about a specific listing ("Customise this" / "Request a quote") goes only to that
  listing's creator, appears in their messages, and they get an email.
- Requests expire after 14 days, or at the end of the needed-by date if that is sooner.
"""

from datetime import datetime, time, timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import status

from apps.catalog import selectors as catalog_selectors
from apps.core.exceptions import DomainError, InvalidStatusTransition
from apps.core.notifications import notify
from apps.creators.models import round_coordinate
from apps.messaging import services as messaging
from apps.messaging.models import Message
from apps.quotations.models import Quotation

from .models import DEFAULT_LIFETIME_DAYS, Requirement

Status = Requirement.Status

FIELDS = (
    "category",
    "title",
    "description",
    "area",
    "city",
    "pincode",
    "latitude",
    "longitude",
    "is_remote_ok",
    "needed_by",
    "duration",
    "budget",
)


def _error(field, message):
    return DomainError("Please correct the errors below.", code="validation_error", errors={field: [message]})


def _expiry(needed_by):
    expires = timezone.now() + timedelta(days=DEFAULT_LIFETIME_DAYS)
    if needed_by:
        end_of_day = timezone.make_aware(datetime.combine(needed_by, time.max))
        expires = min(expires, end_of_day)
    return expires


@transaction.atomic
def create_requirement(customer, *, target_listing=None, **data):
    if not customer.is_email_verified:
        raise DomainError(
            "Please verify your email address first.",
            code="email_not_verified",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    requirement = Requirement(customer=customer, **{k: v for k, v in data.items() if k in FIELDS})

    if target_listing is not None:
        _attach_listing(requirement, target_listing)

    if not requirement.category.is_active:
        raise _error("category", "This category isn't available.")
    if requirement.needed_by and requirement.needed_by < timezone.localdate():
        raise _error("needed_by", "Choose today or a later date.")
    if not requirement.is_remote_ok and not requirement.city.strip() and requirement.latitude is None:
        raise _error("city", "Tell creators where you need it (a city or your location), or mark it as remote.")

    requirement.latitude = round_coordinate(requirement.latitude)
    requirement.longitude = round_coordinate(requirement.longitude)
    requirement.expires_at = _expiry(requirement.needed_by)
    requirement.save()

    if requirement.is_direct:
        _announce_direct_request(requirement)
    return requirement


def _attach_listing(requirement, listing):
    public = catalog_selectors.public_listings().filter(pk=listing.pk).first()
    if public is None:
        raise _error("listing", "This listing isn't available.")
    if public.creator.user_id == requirement.customer_id:
        raise _error("listing", "You can't send a request about your own listing.")
    if public.is_product and not public.product.is_customisable:
        raise _error("listing", "This product can't be customised. You can message the creator instead.")
    if not public.creator.is_accepting_orders:
        raise _error("listing", "This creator isn't accepting new orders right now.")
    requirement.target_listing = public
    requirement.target_creator = public.creator
    requirement.category = public.category


def _announce_direct_request(requirement):
    listing = requirement.target_listing
    verb = "customise" if listing.is_product else "quote for"
    messaging.post_event(
        requirement.customer,
        requirement.target_creator,
        requirement.customer,
        Message.Kind.REQUEST,
        f"Request to {verb} “{listing.title}”: {requirement.title}",
        listing=listing,
        requirement=requirement,
    )
    notify(
        requirement.target_creator.user,
        subject=f"New request for {listing.title}",
        lines=[
            f"A customer asked you to {verb} “{listing.title}”.",
            "Open the request to read the details and send a quotation.",
        ],
        path=f"/creator/requests/{requirement.pk}",
    )


@transaction.atomic
def close_requirement(requirement, user):
    """The customer no longer needs it. Waiting quotations are closed too."""
    if requirement.customer_id != user.pk:
        raise DomainError("This request isn't yours.", code="not_owner", status_code=status.HTTP_404_NOT_FOUND)
    requirement = Requirement.objects.select_for_update().get(pk=requirement.pk)
    if requirement.status != Status.OPEN:
        raise InvalidStatusTransition("Only an open request can be closed.")
    requirement.status = Status.CLOSED
    requirement.closed_at = timezone.now()
    requirement.save(update_fields=["status", "closed_at", "updated_at"])
    requirement.quotations.filter(status=Quotation.Status.SENT).update(
        status=Quotation.Status.CLOSED, responded_at=timezone.now()
    )
    return requirement
