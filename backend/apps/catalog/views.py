from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.pagination import StandardPagination
from apps.core.permissions import IsApprovedCreator, IsCreator, get_creator_profile

from . import selectors, services
from .models import Listing, ListingImage
from .serializers import (
    CategoryTreeSerializer,
    ImageOrderSerializer,
    ImageUploadSerializer,
    ListingCardSerializer,
    ListingDetailSerializer,
    ListingFilterSerializer,
    ListingImageSerializer,
    ListingWriteSerializer,
    MyListingSerializer,
    NewCategorySerializer,
    PointSerializer,
    SubcategorySerializer,
)


class PublicView(APIView):
    """Readable by anyone; a stale or invalid token never blocks browsing."""

    authentication_classes = ()
    permission_classes = (AllowAny,)


# Public marketplace ---------------------------------------------------------------------------

class CategoryListView(PublicView):
    @extend_schema(responses=CategoryTreeSerializer(many=True))
    def get(self, request):
        return Response(CategoryTreeSerializer(selectors.active_category_tree(), many=True).data)


class ListingListView(PublicView):
    @extend_schema(
        parameters=[ListingFilterSerializer, OpenApiParameter("page", int), OpenApiParameter("page_size", int)],
        responses=ListingCardSerializer(many=True),
    )
    def get(self, request):
        filters = ListingFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        queryset = selectors.filter_listings(selectors.public_listings(), filters.validated_data)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = ListingCardSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)


class ListingDetailView(PublicView):
    @extend_schema(parameters=[PointSerializer], responses=ListingDetailSerializer)
    def get(self, request, slug):
        point = PointSerializer(data=request.query_params)
        point.is_valid(raise_exception=True)
        queryset = selectors.public_listings()
        if "lat" in point.validated_data:
            queryset = selectors.with_distance(queryset, point.validated_data["lat"], point.validated_data["lng"])
        listing = get_object_or_404(queryset, slug=slug)
        return Response(ListingDetailSerializer(listing, context={"request": request}).data)


class ListingCitiesView(PublicView):
    @extend_schema(responses={200: {"type": "array", "items": {"type": "string"}}})
    def get(self, request):
        return Response(selectors.listing_cities())


# Creator's own listings -----------------------------------------------------------------------

class CreatorListingView(APIView):
    """Base for a creator managing their own listings.

    Reading needs a creator profile; every write needs an *approved* creator. The service
    layer repeats that check, so it holds even if a view is misconfigured.
    """

    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "listing_write"

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [IsAuthenticated(), IsCreator()]
        return [IsAuthenticated(), IsApprovedCreator()]

    def get_throttles(self):
        return [] if self.request.method in ("GET", "HEAD", "OPTIONS") else super().get_throttles()

    def my_listings(self):
        profile = get_creator_profile(self.request.user)
        return (
            Listing.objects.filter(creator=profile)
            .exclude(status=Listing.Status.ARCHIVED)
            .select_related("category__parent", "product", "service")
            .prefetch_related("images")
        )

    def get_listing(self, pk):
        return get_object_or_404(self.my_listings(), pk=pk)

    def respond(self, listing, status_code=status.HTTP_200_OK):
        listing = self.get_listing(listing.pk)  # re-read with details and images
        data = MyListingSerializer(listing, context={"request": self.request}).data
        return Response(data, status=status_code)


class MyCategoriesView(CreatorListingView):
    """Add a category that isn't in the list (200 if it already exists)."""

    http_method_names = ["post", "options"]
    throttle_scope = "category_create"

    @extend_schema(request=NewCategorySerializer, responses={200: SubcategorySerializer, 201: SubcategorySerializer})
    def post(self, request):
        serializer = NewCategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category, created = services.add_category(get_creator_profile(request.user), **serializer.validated_data)
        return Response(
            SubcategorySerializer(category).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class MyListingsView(CreatorListingView):
    @extend_schema(responses=MyListingSerializer(many=True))
    def get(self, request):
        serializer = MyListingSerializer(self.my_listings(), many=True, context={"request": request})
        return Response(serializer.data)

    @extend_schema(request=ListingWriteSerializer, responses={201: MyListingSerializer})
    def post(self, request):
        serializer = ListingWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        listing = services.create_listing(get_creator_profile(request.user), **serializer.to_service_kwargs())
        return self.respond(listing, status.HTTP_201_CREATED)


class MyListingDetailView(CreatorListingView):
    @extend_schema(responses=MyListingSerializer)
    def get(self, request, pk):
        return self.respond(self.get_listing(pk))

    @extend_schema(request=ListingWriteSerializer, responses=MyListingSerializer)
    def patch(self, request, pk):
        listing = self.get_listing(pk)
        serializer = ListingWriteSerializer(data=request.data, partial=True, listing=listing)
        serializer.is_valid(raise_exception=True)
        services.update_listing(listing, **serializer.to_service_kwargs())
        return self.respond(listing)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        services.archive(self.get_listing(pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class MyListingPublishView(CreatorListingView):
    @extend_schema(request=None, responses=MyListingSerializer)
    def post(self, request, pk):
        return self.respond(services.publish(self.get_listing(pk)))


class MyListingPauseView(CreatorListingView):
    @extend_schema(request=None, responses=MyListingSerializer)
    def post(self, request, pk):
        return self.respond(services.pause(self.get_listing(pk)))


class MyListingImagesView(CreatorListingView):
    parser_classes = (MultiPartParser, FormParser)
    throttle_scope = "image_upload"

    @extend_schema(
        request={"multipart/form-data": ImageUploadSerializer},
        responses={201: ListingImageSerializer},
    )
    def post(self, request, pk):
        serializer = ImageUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        image = services.add_image(self.get_listing(pk), serializer.validated_data["image"])
        data = ListingImageSerializer(image, context={"request": request}).data
        return Response(data, status=status.HTTP_201_CREATED)


class MyListingImageOrderView(CreatorListingView):
    @extend_schema(request=ImageOrderSerializer, responses=MyListingSerializer)
    def post(self, request, pk):
        listing = self.get_listing(pk)
        serializer = ImageOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.reorder_images(listing, serializer.validated_data["order"])
        return self.respond(listing)


class MyListingImageDetailView(CreatorListingView):
    @extend_schema(responses={204: None})
    def delete(self, request, pk, image_id):
        image = get_object_or_404(ListingImage, pk=image_id, listing=self.get_listing(pk))
        services.delete_image(image)
        return Response(status=status.HTTP_204_NO_CONTENT)
