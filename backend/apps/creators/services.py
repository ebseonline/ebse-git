"""Creator profile business rules: becoming a creator, editing, and the approval lifecycle.

DRAFT → PENDING_REVIEW → APPROVED
PENDING_REVIEW → REJECTED → (edit) → PENDING_REVIEW
APPROVED ⇄ SUSPENDED
"""

from django.db import transaction
from django.utils import timezone
from rest_framework import status

from apps.core.exceptions import DomainError, InvalidStatusTransition
from apps.core.permissions import get_creator_profile

from .models import CreatorProfile

Status = CreatorProfile.ApprovalStatus

# Fields a creator may edit themselves.
EDITABLE_FIELDS = (
    "display_name",
    "bio",
    "area",
    "city",
    "pincode",
    "latitude",
    "longitude",
    "service_radius_km",
    "offers_pickup",
    "offers_creator_delivery",
    "offers_creator_travel",
    "offers_courier",
    "is_accepting_orders",
)

# Must be filled in before a profile can be submitted for review.
REQUIRED_FOR_REVIEW = (
    "display_name",
    "bio",
    "area",
    "city",
    "pincode",
    "latitude",
    "longitude",
    "service_radius_km",
)


def become_creator(user, **data):
    """Creates the user's creator profile in DRAFT."""
    if not user.is_email_verified:
        raise DomainError(
            "Please verify your email address first.",
            code="email_not_verified",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if get_creator_profile(user) is not None:
        raise DomainError(
            "You already have a creator profile.",
            code="creator_profile_exists",
            status_code=status.HTTP_409_CONFLICT,
        )
    return CreatorProfile.objects.create(user=user, **_editable(data))


def update_profile(profile, **data):
    """Saves the creator's own edits. Edits never change the approval status."""
    if profile.approval_status == Status.SUSPENDED:
        raise DomainError(
            "Your creator profile is suspended and can't be edited.",
            code="creator_suspended",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    for field, value in _editable(data).items():
        setattr(profile, field, value)
    profile.save()
    return profile


def missing_for_review(profile):
    """{field: [message]} for everything still needed before submitting."""
    errors = {
        field: ["Required before submitting for review."]
        for field in REQUIRED_FOR_REVIEW
        if getattr(profile, field) in (None, "")
    }
    if not profile.fulfilment_options:
        errors["fulfilment"] = ["Choose at least one fulfilment option."]
    return errors


def submit_for_review(profile):
    _check_transition(profile, {Status.DRAFT, Status.REJECTED}, Status.PENDING_REVIEW)
    errors = missing_for_review(profile)
    if errors:
        raise DomainError(
            "Please complete your profile before submitting it for review.",
            code="profile_incomplete",
            errors=errors,
        )
    profile.approval_status = Status.PENDING_REVIEW
    profile.submitted_at = timezone.now()
    profile.save(update_fields=["approval_status", "submitted_at", "updated_at"])
    return profile


def approve(profile, admin_user):
    return _review(profile, admin_user, {Status.PENDING_REVIEW}, Status.APPROVED, note="")


def reject(profile, admin_user, note):
    return _review(profile, admin_user, {Status.PENDING_REVIEW}, Status.REJECTED, note=_required(note))


def suspend(profile, admin_user, note):
    return _review(profile, admin_user, {Status.APPROVED}, Status.SUSPENDED, note=_required(note))


def reinstate(profile, admin_user):
    return _review(profile, admin_user, {Status.SUSPENDED}, Status.APPROVED, note="")


# Helpers --------------------------------------------------------------------------------------

def _editable(data):
    return {field: value for field, value in data.items() if field in EDITABLE_FIELDS}


def _required(note):
    note = (note or "").strip()
    if not note:
        raise DomainError("A note for the creator is required.", code="note_required")
    return note


def _check_transition(profile, allowed_from, target):
    if profile.approval_status not in allowed_from:
        raise InvalidStatusTransition(
            f"Can't change a {profile.get_approval_status_display().lower()} profile "
            f"to {Status(target).label.lower()}."
        )


@transaction.atomic
def _review(profile, admin_user, allowed_from, target, *, note):
    profile = CreatorProfile.objects.select_for_update().get(pk=profile.pk)
    _check_transition(profile, allowed_from, target)
    profile.approval_status = target
    profile.reviewed_by = admin_user
    profile.reviewed_at = timezone.now()
    profile.review_note = note
    profile.save(
        update_fields=["approval_status", "reviewed_by", "reviewed_at", "review_note", "updated_at"]
    )
    return profile
