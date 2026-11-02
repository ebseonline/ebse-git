from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.permissions import IsApprovedCreator, IsEmailVerified, get_creator_profile
from apps.quotations import services as quotation_services
from apps.quotations.models import Quotation
from apps.quotations.serializers import QuotationCreateSerializer, QuotationSerializer

from . import selectors, services
from .models import Requirement
from .serializers import RequirementForCreatorSerializer, RequirementSerializer, RequirementWriteSerializer

QUOTATIONS = Prefetch(
    "quotations",
    queryset=Quotation.objects.select_related("creator", "requirement").prefetch_related("lines"),
)


def customer_view(request, requirement, status_code=status.HTTP_200_OK):
    requirement = selectors.for_customer(request.user).prefetch_related(QUOTATIONS).get(pk=requirement.pk)
    return Response(RequirementSerializer(requirement, context={"request": request}).data, status=status_code)


class MyRequirementsView(APIView):
    """The customer's own "I Need…" requests (GET) and posting a new one (POST)."""

    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "requirement_create"

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEmailVerified()]
        return [IsAuthenticated()]

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    @extend_schema(responses=RequirementSerializer(many=True))
    def get(self, request):
        requirements = selectors.for_customer(request.user).prefetch_related(QUOTATIONS)
        return Response(RequirementSerializer(requirements, many=True, context={"request": request}).data)

    @extend_schema(request=RequirementWriteSerializer, responses={201: RequirementSerializer})
    def post(self, request):
        serializer = RequirementWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        requirement = services.create_requirement(request.user, **serializer.to_service_kwargs())
        return customer_view(request, requirement, status.HTTP_201_CREATED)


class RequirementDetailView(APIView):
    """A request as its customer sees it, or as an eligible creator sees it."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=RequirementSerializer)
    def get(self, request, pk):
        requirement = get_object_or_404(Requirement.objects.select_related("customer"), pk=pk)
        if requirement.customer_id == request.user.pk:
            return customer_view(request, requirement)
        profile = get_creator_profile(request.user)
        if profile is None or not profile.is_verified or not selectors.can_creator_view(profile, requirement):
            return Response({"code": "not_found", "detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        requirement = (
            selectors.open_for_creator(profile).filter(pk=pk).prefetch_related(QUOTATIONS).first()
            or Requirement.objects.select_related("customer", "category__parent", "target_listing")
            .prefetch_related(QUOTATIONS)
            .get(pk=pk)
        )
        context = {"request": request, "creator": profile}
        return Response(RequirementForCreatorSerializer(requirement, context=context).data)


class CloseRequirementView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses=RequirementSerializer)
    def post(self, request, pk):
        requirement = get_object_or_404(Requirement, pk=pk, customer=request.user)
        return customer_view(request, services.close_requirement(requirement, request.user))


class CreatorFeedView(APIView):
    """Open requests an approved creator can quote on (sent to them, or matching their work)."""

    permission_classes = (IsAuthenticated, IsApprovedCreator)

    @extend_schema(responses=RequirementForCreatorSerializer(many=True))
    def get(self, request):
        profile = get_creator_profile(request.user)
        requirements = selectors.open_for_creator(profile).prefetch_related(QUOTATIONS)[:100]
        context = {"request": request, "creator": profile}
        return Response(RequirementForCreatorSerializer(requirements, many=True, context=context).data)


class SendQuotationView(APIView):
    permission_classes = (IsAuthenticated, IsApprovedCreator)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "quotation_send"

    @extend_schema(request=QuotationCreateSerializer, responses={201: QuotationSerializer})
    def post(self, request, pk):
        requirement = get_object_or_404(Requirement.objects.select_related("customer"), pk=pk)
        serializer = QuotationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quotation = quotation_services.send_quotation(
            get_creator_profile(request.user),
            requirement,
            lines=serializer.validated_data["lines"],
            message=serializer.validated_data.get("message", ""),
            valid_days=serializer.validated_data["valid_days"],
        )
        data = QuotationSerializer(quotation, context={"request": request}).data
        return Response(data, status=status.HTTP_201_CREATED)
