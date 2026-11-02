from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsCreator, get_creator_profile

from . import services
from .models import Quotation
from .serializers import QuotationSerializer


def quotation_response(request, quotation):
    quotation = (
        Quotation.objects.select_related("creator", "requirement").prefetch_related("lines").get(pk=quotation.pk)
    )
    return Response(QuotationSerializer(quotation, context={"request": request}).data)


class SentQuotationsView(APIView):
    """Quotations the creator has sent, newest first."""

    permission_classes = (IsAuthenticated, IsCreator)

    @extend_schema(responses=QuotationSerializer(many=True))
    def get(self, request):
        quotations = (
            Quotation.objects.filter(creator=get_creator_profile(request.user))
            .select_related("creator", "requirement")
            .prefetch_related("lines")
        )
        return Response(QuotationSerializer(quotations, many=True, context={"request": request}).data)


class CustomerQuotationAction(APIView):
    permission_classes = (IsAuthenticated,)
    action_name = ""

    @extend_schema(request=None, responses=QuotationSerializer)
    def post(self, request, pk):
        quotation = get_object_or_404(Quotation, pk=pk, requirement__customer=request.user)
        return quotation_response(request, getattr(services, self.action_name)(quotation, request.user))


class AcceptQuotationView(CustomerQuotationAction):
    action_name = "accept"


class DeclineQuotationView(CustomerQuotationAction):
    action_name = "decline"


class WithdrawQuotationView(APIView):
    permission_classes = (IsAuthenticated, IsCreator)

    @extend_schema(request=None, responses=QuotationSerializer)
    def post(self, request, pk):
        profile = get_creator_profile(request.user)
        quotation = get_object_or_404(Quotation, pk=pk, creator=profile)
        return quotation_response(request, services.withdraw(quotation, profile))
