"""Read-side queries for the public marketplace: visibility, search, filters, distance, sorting."""

import math

from django.db.models import Case, F, FloatField, Prefetch, Q, Value, When
from django.db.models.functions import ACos, Cast, Cos, Greatest, Least, Radians, Sin

from apps.creators.models import CreatorProfile

from .models import Category, Listing, ListingType

EARTH_RADIUS_KM = 6371.0
KM_PER_DEGREE_LATITUDE = 111.0
MAX_SEARCH_WORDS = 6


def public_listings():
    """Listings anyone may see: published, by an approved creator whose account is active.

    A suspended creator's listings are excluded here without being modified, so they reappear
    as soon as the creator is reinstated.
    """
    return (
        Listing.objects.filter(
            status=Listing.Status.PUBLISHED,
            creator__approval_status=CreatorProfile.ApprovalStatus.APPROVED,
            creator__user__is_active=True,
        )
        .select_related("category__parent", "creator", "product", "service")
        .prefetch_related("images")
    )


def active_category_tree():
    children = Category.objects.filter(is_active=True)
    return Category.objects.filter(parent__isnull=True, is_active=True).prefetch_related(
        Prefetch("children", queryset=children)
    )


def distance_km_expression(latitude, longitude, *, lat_field, lng_field):
    """Great-circle distance in km from a point to the row's stored (approximate) coordinates."""
    lat = Radians(Value(float(latitude), output_field=FloatField()))
    lng = Radians(Value(float(longitude), output_field=FloatField()))
    row_lat = Radians(Cast(F(lat_field), FloatField()))
    row_lng = Radians(Cast(F(lng_field), FloatField()))
    cosine = Cos(lat) * Cos(row_lat) * Cos(row_lng - lng) + Sin(lat) * Sin(row_lat)
    # Clamp: rounding can push the value a hair outside acos' domain.
    clamped = Least(Greatest(cosine, Value(-1.0)), Value(1.0))
    distance = Value(EARTH_RADIUS_KM) * ACos(clamped, output_field=FloatField())
    # PostgreSQL's GREATEST/LEAST ignore NULLs, so a row without coordinates would come out as
    # acos(-1) = half the planet. Unknown location means unknown distance.
    unknown = Q(**{f"{lat_field}__isnull": True}) | Q(**{f"{lng_field}__isnull": True})
    return Case(When(unknown, then=Value(None)), default=distance, output_field=FloatField())


def with_distance(queryset, latitude, longitude):
    return queryset.annotate(
        distance=distance_km_expression(
            latitude, longitude, lat_field="creator__latitude", lng_field="creator__longitude"
        )
    )


def filter_listings(queryset, filters):
    """Applies validated filters (see ListingFilterSerializer). Returns an ordered queryset."""
    listing_type = filters.get("type")
    if listing_type:
        queryset = queryset.filter(listing_type=listing_type)

    category = filters.get("category")
    if category:
        queryset = queryset.filter(Q(category__slug=category) | Q(category__parent__slug=category))

    creator = filters.get("creator")
    if creator:
        queryset = queryset.filter(creator__slug=creator)

    for word in (filters.get("q") or "").split()[:MAX_SEARCH_WORDS]:
        queryset = queryset.filter(
            Q(title__icontains=word)
            | Q(description__icontains=word)
            | Q(category__name__icontains=word)
            | Q(category__parent__name__icontains=word)
            | Q(creator__display_name__icontains=word)
        )

    if filters.get("min_price") is not None:
        queryset = queryset.filter(price__gte=filters["min_price"])
    if filters.get("max_price") is not None:
        queryset = queryset.filter(price__lte=filters["max_price"])

    if filters.get("customisable"):
        queryset = queryset.filter(listing_type=ListingType.PRODUCT, product__is_customisable=True)

    fulfilment = filters.get("fulfilment")
    if fulfilment:
        queryset = queryset.filter(**{f"offers_{fulfilment}": True})

    # Courier and online listings are available wherever the customer is.
    anywhere = Q(offers_courier=True) | Q(offers_online=True)

    city = filters.get("city")
    if city:
        queryset = queryset.filter(Q(creator__city__iexact=city) | anywhere)

    latitude, longitude = filters.get("lat"), filters.get("lng")
    has_point = latitude is not None and longitude is not None
    if has_point:
        queryset = with_distance(queryset, latitude, longitude)
        radius = filters.get("radius_km")
        if radius:
            queryset = queryset.filter(_within(latitude, longitude, radius) | anywhere)

    return _order(queryset, filters.get("ordering") or "newest", has_point)


def _within(latitude, longitude, radius_km):
    # Cheap bounding box first, exact distance second.
    lat_delta = radius_km / KM_PER_DEGREE_LATITUDE
    lng_delta = radius_km / (KM_PER_DEGREE_LATITUDE * max(math.cos(math.radians(float(latitude))), 0.01))
    return Q(
        creator__latitude__range=(float(latitude) - lat_delta, float(latitude) + lat_delta),
        creator__longitude__range=(float(longitude) - lng_delta, float(longitude) + lng_delta),
        distance__lte=radius_km,
    )


def _order(queryset, ordering, has_point):
    newest = ("-published_at", "-created_at")
    if ordering == "price":
        return queryset.order_by("price", *newest)
    if ordering == "-price":
        return queryset.order_by("-price", *newest)
    if ordering == "featured":
        return queryset.order_by("-is_featured", *newest)
    if ordering == "distance" and has_point:
        return queryset.order_by(F("distance").asc(nulls_last=True), *newest)
    return queryset.order_by(*newest)


def listing_cities():
    """Cities that currently have public listings, for the location selector."""
    seen = {}
    names = public_listings().order_by().values_list("creator__city", flat=True).distinct()
    for name in names:
        name = (name or "").strip()
        if name:
            seen.setdefault(name.casefold(), name.title())
    return sorted(seen.values())
