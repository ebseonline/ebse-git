from decimal import Decimal, InvalidOperation

from rest_framework import serializers

from .models import CreatorProfile, PortfolioItem, round_coordinate


class PortfolioItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = PortfolioItem
        fields = ["id", "image", "thumbnail", "caption"]
        read_only_fields = ["id", "image", "thumbnail"]


class ApproxCoordinateField(serializers.DecimalField):
    """Accepts any precision (e.g. browser geolocation) and rounds to ~100 m."""

    def __init__(self, limit, **kwargs):
        super().__init__(
            max_digits=9,
            decimal_places=6,
            min_value=Decimal(-limit),
            max_value=Decimal(limit),
            coerce_to_string=False,
            allow_null=True,
            required=False,
            **kwargs,
        )

    def to_internal_value(self, data):
        try:
            data = round_coordinate(data)
        except (InvalidOperation, TypeError, ValueError):
            self.fail("invalid")
        return super().to_internal_value(data)


class CreatorProfileSerializer(serializers.ModelSerializer):
    """The creator's own profile (private fields included)."""

    latitude = ApproxCoordinateField(limit=90)
    longitude = ApproxCoordinateField(limit=180)
    is_verified = serializers.BooleanField(read_only=True)
    photo = serializers.ImageField(read_only=True)
    photo_thumbnail = serializers.ImageField(read_only=True)
    portfolio = PortfolioItemSerializer(many=True, read_only=True)

    class Meta:
        model = CreatorProfile
        fields = [
            "id",
            "slug",
            "display_name",
            "photo",
            "photo_thumbnail",
            "portfolio",
            "bio",
            "area",
            "city",
            "pincode",
            "latitude",
            "longitude",
            "service_radius_km",
            "offers_pickup",
            "offers_creator_delivery",
            "offers_creator_travel",
            "offers_courier",
            "is_accepting_orders",
            "approval_status",
            "is_verified",
            "review_note",
            "submitted_at",
            "reviewed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "slug",
            "approval_status",
            "review_note",
            "submitted_at",
            "reviewed_at",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "display_name": {"allow_blank": False},
        }


class PublicCreatorProfileSerializer(serializers.ModelSerializer):
    """What anyone can see. Never includes coordinates, contact details or the user account."""

    is_verified = serializers.BooleanField(read_only=True)
    photo = serializers.ImageField(read_only=True)
    photo_thumbnail = serializers.ImageField(read_only=True)
    portfolio = PortfolioItemSerializer(many=True, read_only=True)

    class Meta:
        model = CreatorProfile
        fields = [
            "slug",
            "display_name",
            "photo",
            "photo_thumbnail",
            "portfolio",
            "bio",
            "area",
            "city",
            "service_radius_km",
            "offers_pickup",
            "offers_creator_delivery",
            "offers_creator_travel",
            "offers_courier",
            "is_accepting_orders",
            "is_verified",
        ]
        read_only_fields = fields


class PublicCreatorCardSerializer(PublicCreatorProfileSerializer):
    """Creator summary for discovery lists."""

    listing_count = serializers.IntegerField(read_only=True)

    class Meta(PublicCreatorProfileSerializer.Meta):
        fields = [
            "slug",
            "display_name",
            "photo_thumbnail",
            "bio",
            "area",
            "city",
            "is_accepting_orders",
            "is_verified",
            "listing_count",
        ]
        read_only_fields = fields


class CreatorFilterSerializer(serializers.Serializer):
    """Query parameters of the public creator list."""

    q = serializers.CharField(required=False, max_length=100)
    city = serializers.CharField(required=False, max_length=100)
    lat = serializers.FloatField(required=False, min_value=-90, max_value=90)
    lng = serializers.FloatField(required=False, min_value=-180, max_value=180)
    radius_km = serializers.IntegerField(required=False, min_value=1, max_value=500)

    def validate(self, attrs):
        if ("lat" in attrs) != ("lng" in attrs):
            raise serializers.ValidationError({"lat": ["Provide both lat and lng."]})
        if "radius_km" in attrs and "lat" not in attrs:
            raise serializers.ValidationError({"radius_km": ["A location (lat and lng) is required."]})
        return attrs
