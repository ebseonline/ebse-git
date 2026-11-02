from rest_framework import serializers

from apps.catalog.models import Category, Listing
from apps.catalog.serializers import ListingCategorySerializer
from apps.creators.serializers import ApproxCoordinateField
from apps.quotations.serializers import CreatorBriefSerializer, QuotationSerializer

from .models import Requirement


def short_name(user):
    """What creators see of a customer: first name and last initial, never contact details."""
    last = f" {user.last_name[:1]}." if user.last_name else ""
    return f"{user.first_name or user.username}{last}"


class ListingBriefSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    listing_type = serializers.CharField()


class RequirementWriteSerializer(serializers.Serializer):
    category = serializers.SlugRelatedField(
        slug_field="slug",
        queryset=Category.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    listing = serializers.SlugRelatedField(
        slug_field="slug",
        queryset=Listing.objects.all(),
        required=False,
        help_text="Send the request privately to this listing's creator (Customise / Request a quote).",
    )
    title = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=3000)
    area = serializers.CharField(max_length=100, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    pincode = serializers.RegexField(r"^[1-9][0-9]{5}$", required=False, allow_blank=True,
                                     error_messages={"invalid": "Enter a valid 6-digit pincode."})
    latitude = ApproxCoordinateField(limit=90)
    longitude = ApproxCoordinateField(limit=180)
    is_remote_ok = serializers.BooleanField(required=False, default=False)
    needed_by = serializers.DateField(required=False, allow_null=True)
    duration = serializers.CharField(max_length=60, required=False, allow_blank=True)
    budget = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=1, required=False, allow_null=True)

    def validate(self, attrs):
        if attrs.get("category") is None:
            attrs.pop("category", None)
        if "listing" not in attrs and "category" not in attrs:
            raise serializers.ValidationError({"category": ["Choose a category."]})
        if ("latitude" in attrs) != ("longitude" in attrs):
            raise serializers.ValidationError({"latitude": ["Provide both latitude and longitude."]})
        return attrs

    def to_service_kwargs(self):
        data = dict(self.validated_data)
        listing = data.pop("listing", None)
        if listing is not None:
            data.setdefault("category", listing.category)
        return {**data, "target_listing": listing}


class _RequirementBase(serializers.ModelSerializer):
    status = serializers.CharField(source="effective_status", read_only=True)
    category = ListingCategorySerializer(read_only=True)
    listing = ListingBriefSerializer(source="target_listing", read_only=True, allow_null=True)
    is_direct = serializers.BooleanField(read_only=True)

    COMMON = [
        "id",
        "title",
        "description",
        "status",
        "category",
        "listing",
        "is_direct",
        "area",
        "city",
        "is_remote_ok",
        "needed_by",
        "duration",
        "budget",
        "expires_at",
        "created_at",
    ]


class RequirementSerializer(_RequirementBase):
    """The customer's own request, with every quotation received."""

    creator = CreatorBriefSerializer(source="target_creator", read_only=True, allow_null=True)
    quotations = serializers.SerializerMethodField()
    quotation_count = serializers.SerializerMethodField()

    class Meta:
        model = Requirement
        fields = [*_RequirementBase.COMMON, "pincode", "creator", "quotation_count", "quotations"]
        read_only_fields = fields

    def _quotations(self, requirement):
        return [
            q for q in requirement.quotations.all()
            if q.status != q.Status.WITHDRAWN
        ]

    def get_quotations(self, requirement) -> list:
        items = sorted(self._quotations(requirement), key=lambda q: q.created_at)
        return QuotationSerializer(items, many=True, context=self.context).data

    def get_quotation_count(self, requirement) -> int:
        return len(self._quotations(requirement))


class RequirementForCreatorSerializer(_RequirementBase):
    """A request as a creator sees it: who asked (first name only), no contact details or exact
    location, and only the creator's own quotation."""

    customer_name = serializers.SerializerMethodField()
    distance_km = serializers.SerializerMethodField()
    my_quotation = serializers.SerializerMethodField()

    class Meta:
        model = Requirement
        fields = [*_RequirementBase.COMMON, "customer_name", "distance_km", "my_quotation"]
        read_only_fields = fields

    def get_customer_name(self, requirement) -> str:
        return short_name(requirement.customer)

    def get_distance_km(self, requirement) -> int | None:
        distance = getattr(requirement, "distance", None)
        return None if distance is None else max(1, round(distance))

    def get_my_quotation(self, requirement) -> dict | None:
        profile = self.context.get("creator")
        mine = next((q for q in requirement.quotations.all() if q.creator_id == getattr(profile, "pk", None)), None)
        return QuotationSerializer(mine, context=self.context).data if mine else None
