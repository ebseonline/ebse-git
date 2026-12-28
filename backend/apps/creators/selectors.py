"""Read-side queries for public (verified) creators: visibility, search and location."""

from django.db.models import Count, Exists, OuterRef, Q

from apps.catalog.models import Listing
from apps.catalog.selectors import MAX_SEARCH_WORDS, distance_km_expression

from .models import CreatorProfile


def public_creators():
    """Creators anyone may see: approved, with an active account. Listings aren't required."""
    return CreatorProfile.objects.filter(
        approval_status=CreatorProfile.ApprovalStatus.APPROVED,
        user__is_active=True,
    )


def filter_creators(queryset, filters):
    """Applies validated filters (see CreatorFilterSerializer), most recently approved first."""
    published = Listing.objects.filter(creator=OuterRef("pk"), status=Listing.Status.PUBLISHED)

    for word in (filters.get("q") or "").split()[:MAX_SEARCH_WORDS]:
        offers_it = published.filter(
            Q(title__icontains=word) | Q(category__name__icontains=word) | Q(category__parent__name__icontains=word)
        )
        queryset = queryset.filter(
            Q(display_name__icontains=word)
            | Q(bio__icontains=word)
            | Q(area__icontains=word)
            | Q(city__icontains=word)
            | Exists(offers_it)
        )

    # As for listings: courier and online work are available wherever the customer is.
    anywhere = Q(offers_courier=True) | Exists(published.filter(Q(offers_courier=True) | Q(offers_online=True)))

    city = filters.get("city")
    if city:
        queryset = queryset.filter(Q(city__iexact=city) | anywhere)

    radius = filters.get("radius_km")
    if radius:
        distance = distance_km_expression(
            filters["lat"], filters["lng"], lat_field="latitude", lng_field="longitude"
        )
        queryset = queryset.annotate(distance=distance).filter(Q(distance__lte=radius) | anywhere)

    return queryset.annotate(
        listing_count=Count("listings", filter=Q(listings__status=Listing.Status.PUBLISHED))
    ).order_by("-reviewed_at", "-created_at")
