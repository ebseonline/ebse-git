from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsCreator, IsEmailVerified, get_creator_profile

from . import services
from .models import CreatorProfile
from .serializers import CreatorProfileSerializer, PublicCreatorProfileSerializer


class MyCreatorProfileView(APIView):
    """GET/PATCH the user's own creator profile; POST = "Become a Creator"."""

    serializer_class = CreatorProfileSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEmailVerified()]
        return [IsAuthenticated(), IsCreator()]

    @extend_schema(responses=CreatorProfileSerializer)
    def get(self, request):
        return Response(CreatorProfileSerializer(get_creator_profile(request.user)).data)

    @extend_schema(request=CreatorProfileSerializer, responses={201: CreatorProfileSerializer})
    def post(self, request):
        serializer = CreatorProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = services.become_creator(request.user, **serializer.validated_data)
        return Response(CreatorProfileSerializer(profile).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=CreatorProfileSerializer, responses=CreatorProfileSerializer)
    def patch(self, request):
        profile = get_creator_profile(request.user)
        serializer = CreatorProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile = services.update_profile(profile, **serializer.validated_data)
        return Response(CreatorProfileSerializer(profile).data)


class SubmitCreatorProfileView(APIView):
    permission_classes = (IsAuthenticated, IsCreator)

    @extend_schema(request=None, responses=CreatorProfileSerializer)
    def post(self, request):
        profile = services.submit_for_review(get_creator_profile(request.user))
        return Response(CreatorProfileSerializer(profile).data)


class PublicCreatorProfileView(APIView):
    """Approved (verified) creators only; anything else is a 404."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(responses=PublicCreatorProfileSerializer)
    def get(self, request, slug):
        profile = get_object_or_404(
            CreatorProfile,
            slug=slug,
            approval_status=CreatorProfile.ApprovalStatus.APPROVED,
            user__is_active=True,
        )
        return Response(PublicCreatorProfileSerializer(profile).data)
