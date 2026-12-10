from rest_framework import serializers

from apps.quotations.serializers import QuotationSerializer, RequirementBriefSerializer
from apps.requirements.serializers import ListingBriefSerializer, short_name

from . import services
from .models import MAX_MESSAGE_LENGTH, Conversation, Message
from .selectors import unread_for


class OrderBriefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    status = serializers.CharField()


class MessageSerializer(serializers.ModelSerializer):
    """A message as a participant sees it: contact details hidden, unless the view says the pair
    has a paid order (context `reveal_contacts`)."""

    body = serializers.SerializerMethodField()
    is_mine = serializers.SerializerMethodField()
    hidden_contact_info = serializers.SerializerMethodField()
    listing = ListingBriefSerializer(read_only=True, allow_null=True)
    requirement = RequirementBriefSerializer(read_only=True, allow_null=True)
    quotation = QuotationSerializer(read_only=True, allow_null=True)
    order = OrderBriefSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Message
        fields = [
            "id",
            "kind",
            "body",
            "is_mine",
            "hidden_contact_info",
            "listing",
            "requirement",
            "quotation",
            "order",
            "created_at",
        ]
        read_only_fields = fields

    def _reveal(self):
        return bool(self.context.get("reveal_contacts"))

    def get_body(self, message) -> str:
        return message.body if self._reveal() else message.visible_body

    def get_hidden_contact_info(self, message) -> bool:
        return message.contains_contact_info and not self._reveal()

    def get_is_mine(self, message) -> bool:
        return message.sender_id == self.context["request"].user.pk


class OtherPartySerializer(serializers.Serializer):
    name = serializers.CharField()
    creator_slug = serializers.CharField(allow_null=True)
    photo = serializers.CharField(allow_null=True)
    is_verified_creator = serializers.BooleanField()


class ConversationSerializer(serializers.ModelSerializer):
    my_role = serializers.SerializerMethodField()
    other = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = ["id", "my_role", "other", "last_message", "last_message_at", "unread_count"]
        read_only_fields = fields

    def _user(self):
        return self.context["request"].user

    def get_my_role(self, conversation) -> str:
        return services.role_of(conversation, self._user())

    def get_other(self, conversation) -> dict:
        request = self.context["request"]
        if services.role_of(conversation, self._user()) == "customer":
            creator = conversation.creator
            photo = request.build_absolute_uri(creator.photo_thumbnail.url) if creator.photo_thumbnail else None
            return {
                "name": creator.display_name,
                "creator_slug": creator.slug,
                "photo": photo,
                "is_verified_creator": creator.is_verified,
            }
        return {"name": short_name(conversation.customer), "creator_slug": None, "photo": None, "is_verified_creator": False}

    def get_unread_count(self, conversation) -> int:
        return unread_for(conversation, self._user()) if hasattr(conversation, "customer_unread") else 0

    def get_last_message(self, conversation) -> dict | None:
        if getattr(conversation, "last_body", None) is None:
            return None
        return {"body": conversation.last_body[:140], "is_mine": conversation.last_sender_id == self._user().pk}


class StartConversationSerializer(serializers.Serializer):
    """Customer → creator: give `creator` (slug), optionally `listing` (slug).
    Creator → customer of a request: give `requirement` (id)."""

    creator = serializers.SlugField(required=False)
    listing = serializers.SlugField(required=False)
    requirement = serializers.UUIDField(required=False)
    body = serializers.CharField(max_length=MAX_MESSAGE_LENGTH)

    def validate(self, attrs):
        if bool(attrs.get("creator")) == bool(attrs.get("requirement")):
            raise serializers.ValidationError({"creator": ["Give either a creator or a request."]})
        return attrs


class SendMessageSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=MAX_MESSAGE_LENGTH)
