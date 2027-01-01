"""Listing business rules. Views and the admin call these; they hold no HTTP logic.

Creator-side statuses:  DRAFT → PUBLISHED ⇄ PAUSED, any of these → ARCHIVED ("delete").
Admin moderation:       any → REMOVED (with a reason), REMOVED → PAUSED/DRAFT (restore).

Only approved creators may create, edit or publish listings. A listing is publicly visible
only while it is PUBLISHED and its creator is approved and active (see selectors.py), so a
suspended creator's listings disappear and come back on reinstatement without being changed.
"""

import re

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status

from apps.core.exceptions import DomainError, InvalidStatusTransition
from apps.core.images import delete_files_later
from apps.creators.models import CreatorProfile

from . import images
from .models import (
    MAX_LISTING_IMAGES,
    Category,
    Listing,
    ListingImage,
    ListingType,
    ProductDetails,
    ServiceDetails,
)

Status = Listing.Status

COMMON_FIELDS = (
    "category",
    "title",
    "description",
    "price",
    "offers_pickup",
    "offers_creator_delivery",
    "offers_creator_travel",
    "offers_courier",
    "offers_online",
)

FULFILMENT_FIELDS = (
    "offers_pickup",
    "offers_creator_delivery",
    "offers_creator_travel",
    "offers_courier",
    "offers_online",
)

# Which fulfilment options make sense for each listing type.
ALLOWED_FULFILMENT = {
    ListingType.PRODUCT: {"offers_pickup", "offers_creator_delivery", "offers_courier"},
    ListingType.SERVICE: {"offers_creator_travel", "offers_pickup", "offers_online"},
}

EDITABLE_STATUSES = {Status.DRAFT, Status.PUBLISHED, Status.PAUSED}


# Authorization --------------------------------------------------------------------------------

def require_approved_creator(profile):
    """Listings can only be created, changed or published by an approved creator."""
    if profile is None:
        raise DomainError(
            "You need an approved creator profile to offer products or services.",
            code="creator_required",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if profile.approval_status == CreatorProfile.ApprovalStatus.SUSPENDED:
        raise DomainError(
            "Your creator profile is suspended, so your listings can't be changed.",
            code="creator_suspended",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if not profile.is_verified:
        raise DomainError(
            "Your creator profile must be approved before you can offer products or services.",
            code="approved_creator_required",
            status_code=status.HTTP_403_FORBIDDEN,
        )


# Categories -----------------------------------------------------------------------------------

CREATOR_CATEGORY_SORT_ORDER = 1000  # after EBSE's own categories


def add_category(profile, *, name, listing_type):
    """A creator adds a category missing from the list. It is live at once; staff can edit or
    deactivate it in the admin. Returns (category, created): an existing match is reused.
    """
    require_approved_creator(profile)
    name = " ".join(name.split())
    if (
        len(name) < 3
        or not any(char.isalpha() for char in name)
        or re.search(r"[@<>#]|https?:|www\.|(?:\d[\s-]?){6,}", name, re.IGNORECASE)
    ):
        raise _category_error("Enter a short category name, like “Pottery”.")

    existing = _matching_category(name, listing_type)
    if existing:
        return existing, False

    base = slugify(name)[:90] or "category"
    slug, number = base, 1
    while Category.objects.filter(slug=slug).exists():
        number += 1
        slug = f"{base}-{number}"
    try:
        with transaction.atomic():
            category = Category.objects.create(
                name=name,
                slug=slug,
                kind=listing_type,
                sort_order=CREATOR_CATEGORY_SORT_ORDER,
                created_by=profile,
            )
    except IntegrityError:  # someone added the same one at the same moment
        existing = _matching_category(name, listing_type)
        if existing is None:
            raise
        return existing, False
    return category, True


def _matching_category(name, listing_type):
    """The usable category with this name, ignoring case; an error if it can't be used."""
    matches = [c for c in Category.objects.filter(name__iexact=name) if c.accepts(listing_type)]
    if not matches:
        return None
    active = [c for c in matches if c.is_active and (c.parent is None or c.parent.is_active)]
    if not active:
        raise _category_error("This category isn't available. Please choose another one.")
    for category in active:
        if not category.children.filter(is_active=True).exists():
            return category
    raise _category_error(f"“{active[0].name}” is already in the list. Choose one of its subcategories.")


def _category_error(message):
    return DomainError(message, code="invalid_category", errors={"name": [message]})


# Creating and editing -------------------------------------------------------------------------

@transaction.atomic
def create_listing(profile, *, listing_type, details=None, **common):
    require_approved_creator(profile)
    listing = Listing(creator=profile, listing_type=listing_type)
    _apply_common(listing, common)
    _validate(listing)
    listing.save()
    details_model = ProductDetails if listing.is_product else ServiceDetails
    details_model.objects.create(listing=listing, **(details or {}))
    return listing


@transaction.atomic
def update_listing(listing, *, details=None, **common):
    require_approved_creator(listing.creator)
    _require_editable(listing)
    _apply_common(listing, common)
    _validate(listing)
    listing.save()
    if details:
        details_obj = listing.product if listing.is_product else listing.service
        for field, value in details.items():
            setattr(details_obj, field, value)
        details_obj.save()
    return listing


def _apply_common(listing, data):
    for field, value in data.items():
        if field in COMMON_FIELDS:
            setattr(listing, field, value)


def _validate(listing):
    errors = {}
    category = listing.category
    if not category.is_active:
        errors["category"] = ["This category isn't available."]
    elif not category.accepts(listing.listing_type):
        errors["category"] = [f"This category doesn't accept {listing.get_listing_type_display().lower()}s."]
    elif category.children.filter(is_active=True).exists():
        errors["category"] = ["Choose a subcategory."]

    allowed = ALLOWED_FULFILMENT[listing.listing_type]
    chosen = {field for field in FULFILMENT_FIELDS if getattr(listing, field)}
    if not chosen:
        errors["fulfilment"] = ["Choose at least one option."]
    elif chosen - allowed:
        errors["fulfilment"] = [f"Not available for {listing.get_listing_type_display().lower()}s."]

    if errors:
        raise DomainError("Please correct the errors below.", code="validation_error", errors=errors)


def _require_editable(listing):
    if listing.status == Status.REMOVED:
        raise DomainError(
            "This listing was removed by EBSE and can't be changed.",
            code="listing_removed",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if listing.status not in EDITABLE_STATUSES:
        raise InvalidStatusTransition("This listing can't be changed.")


# Status changes by the creator ----------------------------------------------------------------

def publish(listing):
    require_approved_creator(listing.creator)
    _check_transition(listing, {Status.DRAFT, Status.PAUSED}, Status.PUBLISHED)
    _validate(listing)
    if listing.is_product and not listing.images.exists():
        raise DomainError(
            "Add at least one photo before publishing a product.",
            code="image_required",
            errors={"images": ["Add at least one photo before publishing."]},
        )
    listing.status = Status.PUBLISHED
    if listing.published_at is None:  # "newly added" reflects the first publication only
        listing.published_at = timezone.now()
    listing.save(update_fields=["status", "published_at", "updated_at"])
    return listing


def pause(listing):
    require_approved_creator(listing.creator)
    _check_transition(listing, {Status.PUBLISHED}, Status.PAUSED)
    listing.status = Status.PAUSED
    listing.save(update_fields=["status", "updated_at"])
    return listing


def archive(listing):
    """The creator's "delete": hidden everywhere, kept for future order history."""
    require_approved_creator(listing.creator)
    _check_transition(listing, EDITABLE_STATUSES, Status.ARCHIVED)
    listing.status = Status.ARCHIVED
    listing.save(update_fields=["status", "updated_at"])
    return listing


# Images ---------------------------------------------------------------------------------------

def add_image(listing, upload):
    require_approved_creator(listing.creator)
    _require_editable(listing)
    if listing.images.count() >= MAX_LISTING_IMAGES:
        raise DomainError(
            f"A listing can have up to {MAX_LISTING_IMAGES} photos.",
            code="too_many_images",
            errors={"image": [f"A listing can have up to {MAX_LISTING_IMAGES} photos."]},
        )
    image_file, thumbnail_file = images.process_upload(upload)
    last = listing.images.order_by("-sort_order").first()
    return ListingImage.objects.create(
        listing=listing,
        image=image_file,
        thumbnail=thumbnail_file,
        sort_order=(last.sort_order + 1) if last else 0,
    )


def delete_image(image):
    listing = image.listing
    require_approved_creator(listing.creator)
    _require_editable(listing)
    if listing.is_product and listing.status == Status.PUBLISHED and listing.images.count() == 1:
        raise DomainError(
            "A published product needs at least one photo. Add another photo first, or pause the listing.",
            code="image_required",
        )
    stored = [image.image, image.thumbnail]
    image.delete()
    delete_files_later(*stored)  # only after the row is gone for good


@transaction.atomic
def reorder_images(listing, image_ids):
    """`image_ids` must be exactly the listing's images, in the wanted order (first = cover)."""
    require_approved_creator(listing.creator)
    _require_editable(listing)
    by_id = {str(image.pk): image for image in listing.images.all()}
    ordered = [str(image_id) for image_id in image_ids]
    if sorted(ordered) != sorted(by_id):
        raise DomainError(
            "The order must include each of this listing's photos exactly once.",
            code="invalid_image_order",
        )
    for position, image_id in enumerate(ordered):
        ListingImage.objects.filter(pk=image_id).update(sort_order=position)


# Moderation by EBSE staff ---------------------------------------------------------------------

def remove(listing, admin_user, note):
    note = (note or "").strip()
    if not note:
        raise DomainError("A reason for the creator is required.", code="note_required")
    _check_transition(listing, set(Status) - {Status.REMOVED}, Status.REMOVED)
    return _moderate(listing, admin_user, Status.REMOVED, note)


def restore(listing, admin_user):
    """Undo a removal. The listing comes back unpublished; the creator decides when to publish."""
    _check_transition(listing, {Status.REMOVED}, Status.PAUSED)
    target = Status.PAUSED if listing.published_at else Status.DRAFT
    return _moderate(listing, admin_user, target, "")


def _moderate(listing, admin_user, target, note):
    listing.status = target
    listing.moderation_note = note
    listing.moderated_by = admin_user
    listing.moderated_at = timezone.now()
    listing.save(update_fields=["status", "moderation_note", "moderated_by", "moderated_at", "updated_at"])
    return listing


def _check_transition(listing, allowed_from, target):
    if listing.status not in allowed_from:
        raise InvalidStatusTransition(
            f"A {listing.get_status_display().lower()} listing can't be changed to "
            f"{Status(target).label.lower()}."
        )
