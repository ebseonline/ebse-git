from rest_framework import serializers

from .models import (
    Category,
    Listing,
    ListingImage,
    ListingType,
    ProductDetails,
    ServiceDetails,
    price_validators,
)

FULFILMENT_FIELDS = [
    "offers_pickup",
    "offers_creator_delivery",
    "offers_creator_travel",
    "offers_courier",
    "offers_online",
]


# Categories -----------------------------------------------------------------------------------

class SubcategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["name", "slug", "kind"]


class CategoryTreeSerializer(serializers.ModelSerializer):
    children = SubcategorySerializer(many=True, read_only=True)

    class Meta:
        model = Category
        fields = ["name", "slug", "kind", "is_featured", "children"]


class ListingCategorySerializer(serializers.ModelSerializer):
    parent = SubcategorySerializer(read_only=True)

    class Meta:
        model = Category
        fields = ["name", "slug", "parent"]


# Type-specific details ------------------------------------------------------------------------

class ProductDetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductDetails
        fields = ["quantity", "delivery_charge", "is_customisable", "customisation_details", "preparation_days"]


class ServiceDetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceDetails
        fields = ["pricing_unit", "travel_charge", "expected_duration", "experience_years"]


# Public output --------------------------------------------------------------------------------

class ListingImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ListingImage
        fields = ["id", "image", "thumbnail"]


class ListingCreatorSerializer(serializers.Serializer):
    """Public summary of the creator. Never includes coordinates, contact details or the user."""

    slug = serializers.CharField()
    display_name = serializers.CharField()
    photo = serializers.ImageField(source="photo_thumbnail", allow_null=True)
    is_verified = serializers.BooleanField()
    area = serializers.CharField()
    city = serializers.CharField()
    is_accepting_orders = serializers.BooleanField()


class PublicListingBaseSerializer(serializers.ModelSerializer):
    category = ListingCategorySerializer(read_only=True)
    creator = ListingCreatorSerializer(read_only=True)
    fulfilment = serializers.ListField(source="fulfilment_options", child=serializers.CharField(), read_only=True)
    pricing_unit = serializers.SerializerMethodField()
    is_customisable = serializers.SerializerMethodField()
    distance_km = serializers.SerializerMethodField()

    def get_pricing_unit(self, listing) -> str | None:
        return None if listing.is_product else listing.service.pricing_unit

    def get_is_customisable(self, listing) -> bool:
        return listing.is_product and listing.product.is_customisable

    def get_distance_km(self, listing) -> int | None:
        """Whole kilometres only (never the coordinates); present when the request gave a location."""
        distance = getattr(listing, "distance", None)
        return None if distance is None else max(1, round(distance))


class ListingCardSerializer(PublicListingBaseSerializer):
    cover = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = [
            "slug",
            "listing_type",
            "title",
            "price",
            "pricing_unit",
            "is_customisable",
            "is_featured",
            "cover",
            "category",
            "creator",
            "fulfilment",
            "distance_km",
            "published_at",
        ]

    def get_cover(self, listing) -> str | None:
        images = listing.images.all()  # prefetched
        if not images:
            return None
        url = images[0].thumbnail.url
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url


class ListingDetailSerializer(PublicListingBaseSerializer):
    images = ListingImageSerializer(many=True, read_only=True)
    product = serializers.SerializerMethodField()
    service = serializers.SerializerMethodField()
    service_radius_km = serializers.IntegerField(source="creator.service_radius_km", read_only=True)

    class Meta:
        model = Listing
        fields = [
            "slug",
            "listing_type",
            "title",
            "description",
            "price",
            "pricing_unit",
            "is_customisable",
            "is_featured",
            "images",
            "category",
            "creator",
            "service_radius_km",
            "fulfilment",
            "distance_km",
            "product",
            "service",
            "published_at",
        ]

    def get_product(self, listing) -> dict | None:
        return ProductDetailsSerializer(listing.product).data if listing.is_product else None

    def get_service(self, listing) -> dict | None:
        return None if listing.is_product else ServiceDetailsSerializer(listing.service).data


# Creator management ---------------------------------------------------------------------------

class MyListingSerializer(serializers.ModelSerializer):
    """A creator's own listing, as stored (including status and moderation note)."""

    category = ListingCategorySerializer(read_only=True)
    images = ListingImageSerializer(many=True, read_only=True)
    product = serializers.SerializerMethodField()
    service = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = [
            "id",
            "slug",
            "listing_type",
            "status",
            "title",
            "description",
            "price",
            "category",
            *FULFILMENT_FIELDS,
            "images",
            "product",
            "service",
            "is_featured",
            "moderation_note",
            "published_at",
            "created_at",
            "updated_at",
        ]

    def get_product(self, listing) -> dict | None:
        return ProductDetailsSerializer(listing.product).data if listing.is_product else None

    def get_service(self, listing) -> dict | None:
        return None if listing.is_product else ServiceDetailsSerializer(listing.service).data


class ListingWriteSerializer(serializers.Serializer):
    """Input for creating/updating a listing. `listing_type` is set once, at creation."""

    listing_type = serializers.ChoiceField(choices=ListingType.choices)
    category = serializers.SlugRelatedField(slug_field="slug", queryset=Category.objects.filter(is_active=True))
    title = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=5000)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, validators=price_validators)
    offers_pickup = serializers.BooleanField(required=False)
    offers_creator_delivery = serializers.BooleanField(required=False)
    offers_creator_travel = serializers.BooleanField(required=False)
    offers_courier = serializers.BooleanField(required=False)
    offers_online = serializers.BooleanField(required=False)
    product = ProductDetailsSerializer(required=False)
    service = ServiceDetailsSerializer(required=False)

    def __init__(self, *args, listing=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.listing = listing
        if listing is not None:
            self.fields.pop("listing_type")  # immutable after creation

    def validate(self, attrs):
        listing_type = self.listing.listing_type if self.listing else attrs.get("listing_type")
        wrong_block = "service" if listing_type == ListingType.PRODUCT else "product"
        if wrong_block in attrs:
            raise serializers.ValidationError(
                {wrong_block: [f"Not allowed for a {ListingType(listing_type).label.lower()} listing."]}
            )
        return attrs

    def to_service_kwargs(self):
        """validated_data reshaped for services.create_listing / update_listing."""
        data = dict(self.validated_data)
        product, service = data.pop("product", None), data.pop("service", None)
        return {**data, "details": product if product is not None else service}


class NewCategorySerializer(serializers.Serializer):
    name = serializers.CharField(max_length=50)
    listing_type = serializers.ChoiceField(choices=ListingType.choices)


class ImageUploadSerializer(serializers.Serializer):
    image = serializers.FileField()


class ImageOrderSerializer(serializers.Serializer):
    order = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


# Query parameters -----------------------------------------------------------------------------

class PointSerializer(serializers.Serializer):
    """Optional customer location, used only to report an approximate distance."""

    lat = serializers.FloatField(required=False, min_value=-90, max_value=90)
    lng = serializers.FloatField(required=False, min_value=-180, max_value=180)

    def validate(self, attrs):
        if ("lat" in attrs) != ("lng" in attrs):
            raise serializers.ValidationError({"lat": ["Provide both lat and lng."]})
        return attrs


class ListingFilterSerializer(PointSerializer):
    type = serializers.ChoiceField(choices=[("product", "product"), ("service", "service")], required=False)
    category = serializers.SlugField(required=False)
    creator = serializers.SlugField(required=False)
    q = serializers.CharField(required=False, max_length=100)
    city = serializers.CharField(required=False, max_length=100)
    radius_km = serializers.IntegerField(required=False, min_value=1, max_value=500)
    min_price = serializers.DecimalField(required=False, max_digits=10, decimal_places=2, min_value=0)
    max_price = serializers.DecimalField(required=False, max_digits=10, decimal_places=2, min_value=0)
    customisable = serializers.BooleanField(required=False)
    fulfilment = serializers.ChoiceField(
        required=False,
        choices=["pickup", "creator_delivery", "creator_travel", "courier", "online"],
    )
    ordering = serializers.ChoiceField(
        required=False,
        choices=["newest", "price", "-price", "distance", "featured"],
    )

    def validate_type(self, value):
        return value.upper()

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if "radius_km" in attrs and "lat" not in attrs:
            raise serializers.ValidationError({"radius_km": ["A location (lat and lng) is required."]})
        return attrs
