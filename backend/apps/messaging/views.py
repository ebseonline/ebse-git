from django.db.models import OuterRef, Subquery
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.catalog import selectors as catalog_selectors
from apps.core.exceptions import DomainError
from apps.core.permissions import get_creator_profile
from apps.orders.selectors import has_paid_order
from apps.creators.models import CreatorProfile
from apps.requirements.models import Requirement
from apps.requirements.selectors import can_creator_view

from . import selectors, services
from .models import Message
from .serializers import ConversationSerializer, MessageSerializer, SendMessageSerializer, StartConversationSerializer

PAGE = 200


def with_last_message(queryset):
    last = Message.objects.filter(conversation=OuterRef("pk")).order_by("-created_at")
    return queryset.annotate(
        last_body=Subquery(last.values("visible_body")[:1]),
        last_sender_id=Subquery(last.values("sender_id")[:1]),
    )


def message_queryset(conversation):
    return conversation.messages.select_related(
        "listing", "requirement", "quotation__creator", "quotation__requirement", "order"
    ).prefetch_related("quotation__lines")


def message_context(request, conversation):
    return {"request": request, "reveal_contacts": has_paid_order(conversation.customer_id, conversation.creator_id)}


class ConversationListView(APIView):
    """GET: my conversations (as customer and as creator). POST: start or continue one."""

    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "message_send"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    @extend_schema(responses=ConversationSerializer(many=True))
    def get(self, request):
        conversations = with_last_message(selectors.conversations_for(request.user))
        return Response(ConversationSerializer(conversations, many=True, context={"request": request}).data)

    @extend_schema(request=StartConversationSerializer, responses={201: ConversationSerializer})
    def post(self, request):
        serializer = StartConversationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not request.user.is_email_verified:
            raise DomainError(
                "Please verify your email address first.",
                code="email_not_verified",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        if data.get("requirement"):
            profile = get_creator_profile(request.user)
            requirement = get_object_or_404(Requirement, pk=data["requirement"])
            if profile is None or not profile.is_verified or not can_creator_view(profile, requirement):
                raise DomainError("This request isn't available.", code="not_found", status_code=status.HTTP_404_NOT_FOUND)
            conversation = services.start_as_creator(profile, requirement, data["body"])
        else:
            creator = get_object_or_404(CreatorProfile, slug=data["creator"])
            listing = None
            if data.get("listing"):
                listing = catalog_selectors.public_listings().filter(slug=data["listing"], creator=creator).first()
            conversation = services.start_as_customer(request.user, creator, data["body"], listing=listing)

        conversation = with_last_message(selectors.conversations_for(request.user)).get(pk=conversation.pk)
        data = ConversationSerializer(conversation, context={"request": request}).data
        return Response(data, status=status.HTTP_201_CREATED)


class ConversationView(APIView):
    permission_classes = (IsAuthenticated,)

    def get_conversation(self, request, pk):
        return get_object_or_404(with_last_message(selectors.conversations_for(request.user)), pk=pk)


class ConversationDetailView(ConversationView):
    @extend_schema(responses=ConversationSerializer)
    def get(self, request, pk):
        conversation = self.get_conversation(request, pk)
        return Response(ConversationSerializer(conversation, context={"request": request}).data)


class MessagesView(ConversationView):
    """GET messages (oldest first; `?after=<ISO time>` returns only newer ones, for polling).
    POST sends a message."""

    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "message_send"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    @extend_schema(parameters=[OpenApiParameter("after", str)], responses=MessageSerializer(many=True))
    def get(self, request, pk):
        conversation = self.get_conversation(request, pk)
        messages = message_queryset(conversation)
        after = parse_datetime(request.query_params.get("after", "") or "")
        if after:
            messages = messages.filter(created_at__gt=after)[:PAGE]
        else:
            messages = list(messages.order_by("-created_at")[:PAGE])[::-1]  # the latest page, oldest first
        return Response(MessageSerializer(messages, many=True, context=message_context(request, conversation)).data)

    @extend_schema(request=SendMessageSerializer, responses={201: MessageSerializer})
    def post(self, request, pk):
        conversation = self.get_conversation(request, pk)
        serializer = SendMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = services.send_text(conversation, request.user, serializer.validated_data["body"])
        message = message_queryset(conversation).get(pk=message.pk)
        data = MessageSerializer(message, context=message_context(request, conversation)).data
        return Response(data, status=status.HTTP_201_CREATED)


class MarkReadView(ConversationView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request, pk):
        services.mark_read(self.get_conversation(request, pk), request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UnreadView(APIView):
    """Polled by the header for the unread badge."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=inline_serializer("Unread", {"unread_messages": serializers.IntegerField()}))
    def get(self, request):
        return Response({"unread_messages": selectors.total_unread(request.user)})
