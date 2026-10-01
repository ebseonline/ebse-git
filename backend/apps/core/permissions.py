from django.core.exceptions import ObjectDoesNotExist
from rest_framework.permissions import BasePermission


def get_creator_profile(user):
    """The user's CreatorProfile, or None. Safe for anonymous users."""
    if not user or not user.is_authenticated:
        return None
    try:
        return user.creator_profile
    except ObjectDoesNotExist:
        return None


class IsEmailVerified(BasePermission):
    message = "Please verify your email address first."
    code = "email_not_verified"

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_email_verified)


class IsCreator(BasePermission):
    message = "You need a creator profile for this."
    code = "creator_required"

    def has_permission(self, request, view):
        return get_creator_profile(request.user) is not None


class IsApprovedCreator(BasePermission):
    message = "Your creator profile must be approved for this."
    code = "approved_creator_required"

    def has_permission(self, request, view):
        profile = get_creator_profile(request.user)
        return profile is not None and profile.is_verified


class IsOwner(BasePermission):
    """Object-level: the object belongs to the requesting user.

    Ownership is read from `user`, `customer`, or `creator.user` on the object.
    """

    message = "You do not have access to this."
    code = "not_owner"

    def has_object_permission(self, request, view, obj):
        return request.user.is_authenticated and get_owner(obj) == request.user


def get_owner(obj):
    for attr in ("user", "customer"):
        if hasattr(obj, attr):
            return getattr(obj, attr)
    creator = getattr(obj, "creator", None)
    return getattr(creator, "user", None)
