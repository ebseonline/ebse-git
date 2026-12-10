from datetime import timedelta

from rest_framework import serializers

from apps.catalog.models import Listing
from apps.creators.models import CreatorProfile
from apps.quotations.models import Quotation
from apps.quotations.serializers import CreatorBriefSerializer
from apps.requirements.serializers import ListingBriefSerializer, short_name

from . import services
from .models import AUTO_COMPLETE_DAYS, MAX_QUANTITY, CartItem, Fulfilment, Order, OrderLine, OrderStatusEvent


# Cart ------------------------------------------------------------------------------------------

class CartListingSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    price = serializers.DecimalField(max_digits=10, decimal_places=2)
    image = serializers.SerializerMethodField()
    stock = serializers.IntegerField(source="product.quantity")
    is_available = serializers.SerializerMethodField()

    def get_image(self, listing) -> str | None:
        image = next(iter(listing.images.all()), None)
        if image is None:
            return None
        return self.context["request"].build_absolute_uri((image.thumbnail or image.image).url)

    def get_is_available(self, listing) -> bool:
        return listing.pk in self.context["available_ids"]


class CartItemSerializer(serializers.ModelSerializer):
    listing = CartListingSerializer(read_only=True)
    amount = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = ["id", "listing", "quantity", "amount"]

    def get_amount(self, item) -> str:
        return f"{item.listing.price * item.quantity:.2f}"


class CartItemCreateSerializer(serializers.Serializer):
    listing = serializers.SlugRelatedField(slug_field="slug", queryset=Listing.objects.select_related("product"))
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_QUANTITY, default=1)


class CartItemUpdateSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_QUANTITY)


# Checkout --------------------------------------------------------------------------------------

class CheckoutSourceSerializer(serializers.Serializer):
    """Exactly one of: `listing` (+ `quantity`) for Buy/Book now, `creator` for that creator's
    products in the cart, or `quotation` for an accepted quotation."""

    listing = serializers.SlugRelatedField(
        slug_field="slug", queryset=Listing.objects.all(), required=False, allow_null=True
    )
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_QUANTITY, default=1)
    creator = serializers.SlugRelatedField(
        slug_field="slug", queryset=CreatorProfile.objects.select_related("user"), required=False, allow_null=True
    )
    quotation = serializers.PrimaryKeyRelatedField(
        queryset=Quotation.objects.select_related("requirement__target_listing", "creator__user"),
        required=False,
        allow_null=True,
    )
    fulfilment = serializers.ChoiceField(choices=Fulfilment.choices, required=False, allow_null=True)

    def validate(self, attrs):
        given = [key for key in ("listing", "creator", "quotation") if attrs.get(key)]
        if len(given) != 1:
            raise serializers.ValidationError({"listing": ["Choose one thing to order."]})
        return attrs

    def order_source(self):
        data = self.validated_data
        if data.get("listing"):
            return {"listing": data["listing"], "quantity": data["quantity"]}
        if data.get("creator"):
            return {"creator": data["creator"]}
        return {"quotation": data["quotation"]}


class PlaceOrderSerializer(CheckoutSourceSerializer):
    fulfilment = serializers.ChoiceField(choices=Fulfilment.choices)
    contact_name = serializers.CharField(required=False, allow_blank=True, max_length=100)
    contact_phone = serializers.CharField(required=False, allow_blank=True, max_length=20)
    address_line = serializers.CharField(required=False, allow_blank=True, max_length=200)
    area = serializers.CharField(required=False, allow_blank=True, max_length=100)
    city = serializers.CharField(required=False, allow_blank=True, max_length=100)
    pincode = serializers.CharField(required=False, allow_blank=True, max_length=6)
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000)

    def checkout(self):
        keys = ("fulfilment", "contact_name", "contact_phone", "address_line", "area", "city", "pincode", "note")
        return {key: self.validated_data.get(key, "") for key in keys}


class DraftLineSerializer(serializers.Serializer):
    kind = serializers.CharField()
    description = serializers.CharField()
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    quantity = serializers.IntegerField()
    unit_label = serializers.CharField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    listing = ListingBriefSerializer(allow_null=True)


class CheckoutSummarySerializer(serializers.Serializer):
    creator = CreatorBriefSerializer()
    creator_area = serializers.SerializerMethodField()
    lines = DraftLineSerializer(many=True)
    fulfilment_options = serializers.ListField(child=serializers.CharField())
    fulfilment = serializers.CharField(allow_null=True)
    needs_address = serializers.SerializerMethodField()
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2)
    platform_fee = serializers.DecimalField(max_digits=8, decimal_places=2)
    total = serializers.DecimalField(max_digits=12, decimal_places=2)
    quotation = serializers.SerializerMethodField()

    def get_creator_area(self, draft) -> str:
        return ", ".join(filter(None, [draft.creator.area, draft.creator.city]))

    def get_needs_address(self, draft) -> bool:
        return draft.fulfilment in services.ADDRESS_FULFILMENT

    def get_quotation(self, draft) -> dict | None:
        if draft.quotation is None:
            return None
        quotation = draft.quotation
        return {"id": str(quotation.pk), "title": quotation.requirement.title, "requirement_id": str(quotation.requirement_id)}


# Orders ----------------------------------------------------------------------------------------

class OrderLineSerializer(serializers.ModelSerializer):
    listing = ListingBriefSerializer(read_only=True, allow_null=True)

    class Meta:
        model = OrderLine
        fields = ["kind", "description", "unit_price", "quantity", "unit_label", "amount", "listing"]


class OrderEventSerializer(serializers.ModelSerializer):
    by = serializers.SerializerMethodField()

    class Meta:
        model = OrderStatusEvent
        fields = ["to_status", "by", "note", "created_at"]

    def get_by(self, event) -> str:
        order = self.context["order"]
        if event.actor_id is None:
            return "ebse"
        if event.actor_id == order.customer_id:
            return "customer"
        if event.actor_id == order.creator.user_id:
            return "creator"
        return "ebse"


class OrderSerializer(serializers.ModelSerializer):
    my_role = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    creator = CreatorBriefSerializer(read_only=True)
    creator_area = serializers.SerializerMethodField()
    customer_name = serializers.SerializerMethodField()
    lines = OrderLineSerializer(many=True, read_only=True)
    address = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()
    quotation = serializers.SerializerMethodField()
    events = serializers.SerializerMethodField()
    actions = serializers.SerializerMethodField()
    payment = serializers.SerializerMethodField()
    auto_complete_at = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "status",
            "status_label",
            "my_role",
            "creator",
            "creator_area",
            "customer_name",
            "fulfilment",
            "lines",
            "subtotal",
            "platform_fee",
            "total",
            "note",
            "address",
            "contact",
            "quotation",
            "payment",
            "cancel_reason",
            "problem_note",
            "events",
            "actions",
            "auto_complete_at",
            "created_at",
            "paid_at",
            "delivered_at",
            "completed_at",
            "cancelled_at",
        ]
        read_only_fields = fields

    def _user(self):
        return self.context["request"].user

    def get_my_role(self, order) -> str:
        return "customer" if order.customer_id == self._user().pk else "creator"

    def get_creator_area(self, order) -> str:
        return ", ".join(filter(None, [order.creator.area, order.creator.city]))

    def get_customer_name(self, order) -> str:
        return short_name(order.customer)

    def get_address(self, order) -> dict | None:
        """The delivery address: always to the customer, to the creator only once paid."""
        if not order.needs_address:
            return None
        if self.get_my_role(order) == "creator" and not order.is_paid:
            return None
        return {key: getattr(order, key) for key in ("contact_name", "contact_phone", "address_line", "area", "city", "pincode")}

    def get_contact(self, order) -> dict | None:
        """The other side's contact details, shared only once the order is paid (decision 8)."""
        if not order.is_paid:
            return None
        if self.get_my_role(order) == "customer":
            user = order.creator.user
            return {"name": order.creator.display_name, "email": user.email, "phone": user.phone or ""}
        user = order.customer
        return {
            "name": user.get_full_name() or user.username,
            "email": user.email,
            "phone": order.contact_phone or user.phone or "",
        }

    def get_quotation(self, order) -> dict | None:
        if order.quotation_id is None:
            return None
        quotation = order.quotation
        return {"id": str(quotation.pk), "title": quotation.requirement.title, "requirement_id": str(quotation.requirement_id)}

    def get_events(self, order) -> list:
        return OrderEventSerializer(order.events.all(), many=True, context={"order": order}).data

    def get_actions(self, order) -> list[str]:
        return services.allowed_actions(order, self._user())

    def get_payment(self, order) -> dict | None:
        payment = next(iter(order.payments.all()), None)  # newest first
        if payment is None:
            return None
        return {
            "status": payment.status,
            "is_test": payment.is_test,
            "failure_reason": payment.failure_reason,
            "reference": payment.provider_reference,
        }

    def get_auto_complete_at(self, order) -> str | None:
        if order.status != Order.Status.DELIVERED or order.delivered_at is None:
            return None
        return (order.delivered_at + timedelta(days=AUTO_COMPLETE_DAYS)).isoformat()


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300)


class ProblemSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=1000)


class TestPaymentSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=[("success", "Success"), ("failure", "Failure")])
