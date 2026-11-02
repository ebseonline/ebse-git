from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import StandardPagination
from apps.core.permissions import IsCreator, IsEmailVerified, get_creator_profile

from . import services
from .models import CreatorProfile, PortfolioItem
from .serializers import (
    CreatorProfileSerializer,
    PortfolioItemSerializer,
    PublicCreatorCardSerializer,
    PublicCreatorProfileSerializer,
)


def own_profile_response(request, profile, status_code=status.HTTP_200_OK):
    data = CreatorProfileSerializer(profile, context={"request": request}).data
    return Response(data, status=status_code)


class MyCreatorProfileView(APIView):
    """GET/PATCH the user's own creator profile; POST = "Become a Creator"."""

    serializer_class = CreatorProfileSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEmailVerified()]
        return [IsAuthenticated(), IsCreator()]

    @extend_schema(responses=CreatorProfileSerializer)
    def get(self, request):
        return own_profile_response(request, get_creator_profile(request.user))

    @extend_schema(request=CreatorProfileSerializer, responses={201: CreatorProfileSerializer})
    def post(self, request):
        serializer = CreatorProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = services.become_creator(request.user, **serializer.validated_data)
        return own_profile_response(request, profile, status.HTTP_201_CREATED)

    @extend_schema(request=CreatorProfileSerializer, responses=CreatorProfileSerializer)
    def patch(self, request):
        profile = get_creator_profile(request.user)
        serializer = CreatorProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile = services.update_profile(profile, **serializer.validated_data)
        return own_profile_response(request, profile)


class SubmitCreatorProfileView(APIView):
    permission_classes = (IsAuthenticated, IsCreator)

    @extend_schema(request=None, responses=CreatorProfileSerializer)
    def post(self, request):
        profile = services.submit_for_review(get_creator_profile(request.user))
        return own_profile_response(request, profile)


class PublicCreatorListView(APIView):
    """Verified (approved) creators, most recently approved first."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(responses=PublicCreatorCardSerializer(many=True))
    def get(self, request):
        creators = (
            CreatorProfile.objects.filter(
                approval_status=CreatorProfile.ApprovalStatus.APPROVED,
                user__is_active=True,
            )
            .annotate(listing_count=Count("listings", filter=Q(listings__status="PUBLISHED")))
            .order_by("-reviewed_at", "-created_at")
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(creators, request, view=self)
        data = PublicCreatorCardSerializer(page, many=True, context={"request": request}).data
        return paginator.get_paginated_response(data)


class PublicCreatorProfileView(APIView):
    """Approved (verified) creators only; anything else is a 404."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(responses=PublicCreatorProfileSerializer)
    def get(self, request, slug):
        profile = get_object_or_404(
            CreatorProfile.objects.prefetch_related("portfolio"),
            slug=slug,
            approval_status=CreatorProfile.ApprovalStatus.APPROVED,
            user__is_active=True,
        )
        return Response(PublicCreatorProfileSerializer(profile, context={"request": request}).data)


class CreatorImageUploadSerializer(serializers.Serializer):
    image = serializers.FileField()
    caption = serializers.CharField(max_length=140, required=False, allow_blank=True)


class CaptionSerializer(serializers.Serializer):
    caption = serializers.CharField(max_length=140, allow_blank=True)


class CreatorMediaView(APIView):
    """Photo and portfolio of the logged-in creator (any status except suspended may edit)."""

    permission_classes = (IsAuthenticated, IsCreator)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "image_upload"

    def get_throttles(self):
        return [] if self.request.method in ("GET", "HEAD", "OPTIONS") else super().get_throttles()


class MyPhotoView(CreatorMediaView):
    """Upload (POST, multipart "image") or remove (DELETE) the profile photo."""

    parser_classes = (MultiPartParser, FormParser)

    @extend_schema(request={"multipart/form-data": CreatorImageUploadSerializer}, responses=CreatorProfileSerializer)
    def post(self, request):
        serializer = CreatorImageUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = services.set_photo(get_creator_profile(request.user), serializer.validated_data["image"])
        return own_profile_response(request, profile)

    @extend_schema(responses=CreatorProfileSerializer)
    def delete(self, request):
        return own_profile_response(request, services.remove_photo(get_creator_profile(request.user)))


class MyPortfolioView(CreatorMediaView):
    parser_classes = (MultiPartParser, FormParser)

    @extend_schema(responses=PortfolioItemSerializer(many=True))
    def get(self, request):
        items = get_creator_profile(request.user).portfolio.all()
        return Response(PortfolioItemSerializer(items, many=True, context={"request": request}).data)

    @extend_schema(request={"multipart/form-data": CreatorImageUploadSerializer}, responses={201: PortfolioItemSerializer})
    def post(self, request):
        serializer = CreatorImageUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = services.add_portfolio_item(
            get_creator_profile(request.user),
            serializer.validated_data["image"],
            serializer.validated_data.get("caption", ""),
        )
        data = PortfolioItemSerializer(item, context={"request": request}).data
        return Response(data, status=status.HTTP_201_CREATED)


class MyPortfolioItemView(CreatorMediaView):
    def get_item(self, request, pk):
        return get_object_or_404(PortfolioItem, pk=pk, creator=get_creator_profile(request.user))

    @extend_schema(request=CaptionSerializer, responses=PortfolioItemSerializer)
    def patch(self, request, pk):
        serializer = CaptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = services.update_portfolio_caption(self.get_item(request, pk), serializer.validated_data["caption"])
        return Response(PortfolioItemSerializer(item, context={"request": request}).data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        services.delete_portfolio_item(self.get_item(request, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)
