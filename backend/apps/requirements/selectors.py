"""Which requests a creator may see.

A creator sees an open, unexpired request when it is sent to them directly, or when it is a
public request that:
- is in a category they have published listings in (a request for a top-level category also
  matches listings in its subcategories), and
- is within their service radius (both locations known), or in their city (no coordinates),
  or marked "remote is fine".
They never see their own requests. Requests they already quoted on stay visible to them.
"""

from django.db.models import Q
from django.utils import timezone

from apps.catalog.models import Listing
from apps.catalog.selectors import distance_km_expression

from .models import Requirement

DEFAULT_SERVICE_RADIUS_KM = 25


def _base():
    return Requirement.objects.select_related(
        "customer", "category__parent", "target_listing", "target_creator"
    )


def for_customer(user):
    return _base().filter(customer=user)


def _creator_categories(profile):
    """Ids of the categories (and their parents) the creator has published listings in."""
    ids = set()
    rows = Listing.objects.filter(creator=profile, status=Listing.Status.PUBLISHED).values_list(
        "category_id", "category__parent_id"
    )
    for category_id, parent_id in rows:
        ids.add(category_id)
        if parent_id:
            ids.add(parent_id)
    return ids


def open_for_creator(profile):
    """The creator's feed: open, unexpired requests they may quote on."""
    now = timezone.now()
    queryset = (
        _base()
        .filter(status=Requirement.Status.OPEN, expires_at__gt=now)
        .exclude(customer_id=profile.user_id)
    )

    direct = Q(target_creator=profile)
    public = Q(target_creator__isnull=True, category_id__in=_creator_categories(profile))

    nearby = Q(is_remote_ok=True)
    if profile.city:
        nearby |= Q(latitude__isnull=True, city__iexact=profile.city.strip())
    if profile.latitude is not None and profile.longitude is not None:
        radius = profile.service_radius_km or DEFAULT_SERVICE_RADIUS_KM
        queryset = queryset.annotate(
            distance=distance_km_expression(
                profile.latitude, profile.longitude, lat_field="latitude", lng_field="longitude"
            )
        )
        nearby |= Q(distance__lte=radius)

    return queryset.filter(direct | (public & nearby)).order_by("-created_at")


def can_creator_view(profile, requirement):
    if requirement.customer_id == profile.user_id:
        return False
    if requirement.target_creator_id is not None and requirement.target_creator_id != profile.pk:
        return False
    if requirement.quotations.filter(creator=profile).exists():
        return True
    return open_for_creator(profile).filter(pk=requirement.pk).exists()
