from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify

from apps.core.models import BaseModel

MAX_LISTING_IMAGES = 6
MAX_PRICE = Decimal("9999999.99")

price_validators = [MinValueValidator(Decimal("1")), MaxValueValidator(MAX_PRICE)]
charge_validators = [MinValueValidator(Decimal("0")), MaxValueValidator(MAX_PRICE)]


class ListingType(models.TextChoices):
    PRODUCT = "PRODUCT", "Product"
    SERVICE = "SERVICE", "Service"


class Category(BaseModel):
    """Two-level category tree: top-level categories with optional subcategories."""

    class Kind(models.TextChoices):
        PRODUCT = "PRODUCT", "Products"
        SERVICE = "SERVICE", "Services"
        BOTH = "BOTH", "Products and services"

    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=100, unique=True)

    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )

    kind = models.CharField(
        max_length=10,
        choices=Kind.choices,
        help_text="Which type of listing this category accepts.",
    )

    is_active = models.BooleanField(
        default=True,
        help_text="Inactive categories are hidden and can't receive new listings.",
    )

    is_featured = models.BooleanField(
        default=False,
        help_text="Featured top-level categories are highlighted on the home page.",
    )

    sort_order = models.PositiveSmallIntegerField(default=0)

    created_by = models.ForeignKey(
        "creators.CreatorProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
        help_text="The creator who added this category; empty for EBSE's own categories.",
    )

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["parent", "name"], name="catalog_category_parent_name_unique"),
        ]

    def __str__(self):
        return f"{self.parent.name} › {self.name}" if self.parent_id else self.name

    def clean(self):
        super().clean()
        if self.parent_id:
            if self.parent_id == self.pk:
                raise ValidationError({"parent": "A category can't be its own parent."})
            if self.parent.parent_id:
                raise ValidationError({"parent": "Categories can only be two levels deep."})
            if self.pk and self.children.exists():
                raise ValidationError({"parent": "A category with subcategories can't become a subcategory."})
            if self.parent.kind != self.Kind.BOTH and self.kind != self.parent.kind:
                raise ValidationError({"kind": "A subcategory must accept the same listing type as its parent."})

    def accepts(self, listing_type):
        return self.kind in (self.Kind.BOTH, listing_type)


class Listing(BaseModel):
    """A product or service offered by a creator.

    Shared fields live here; type-specific fields live in ProductDetails / ServiceDetails.
    Status changes go through apps.catalog.services.
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PUBLISHED = "PUBLISHED", "Published"
        PAUSED = "PAUSED", "Paused"
        ARCHIVED = "ARCHIVED", "Archived"  # deleted by the creator; kept for history
        REMOVED = "REMOVED", "Removed by EBSE"

    creator = models.ForeignKey(
        "creators.CreatorProfile",
        on_delete=models.PROTECT,
        related_name="listings",
    )

    listing_type = models.CharField(max_length=10, choices=ListingType.choices)

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="listings",
    )

    title = models.CharField(max_length=120)
    slug = models.SlugField(max_length=160, unique=True, editable=False)
    description = models.TextField(max_length=5000)

    # Product: the price. Service: the starting price, per ServiceDetails.pricing_unit.
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=price_validators)

    # How the customer gets it. Products: pickup, creator delivery, courier.
    # Services: creator travels to the customer, customer visits the creator (pickup), online.
    offers_pickup = models.BooleanField(default=False)
    offers_creator_delivery = models.BooleanField(default=False)
    offers_creator_travel = models.BooleanField(default=False)
    offers_courier = models.BooleanField(default=False)
    offers_online = models.BooleanField(default=False)

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )

    published_at = models.DateTimeField(null=True, blank=True)

    is_featured = models.BooleanField(
        default=False,
        help_text="Set by EBSE staff: shown first among newly added listings.",
    )

    # Moderation (admin removal)
    moderation_note = models.TextField(blank=True, help_text="Reason shown to the creator when removed.")
    moderated_at = models.DateTimeField(null=True, blank=True)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "listing_type", "-published_at"]),
        ]

    def __str__(self):
        return self.title

    @property
    def is_product(self):
        return self.listing_type == ListingType.PRODUCT

    @property
    def fulfilment_options(self):
        return [
            name
            for name, enabled in (
                ("pickup", self.offers_pickup),
                ("creator_delivery", self.offers_creator_delivery),
                ("creator_travel", self.offers_creator_travel),
                ("courier", self.offers_courier),
                ("online", self.offers_online),
            )
            if enabled
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            # The id suffix keeps slugs unique and stable when the title changes later.
            self.slug = f"{slugify(self.title)[:100] or 'listing'}-{self.id.hex[:8]}"
        super().save(*args, **kwargs)


class ProductDetails(models.Model):
    listing = models.OneToOneField(
        Listing,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="product",
    )

    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MaxValueValidator(100000)],
        help_text="Units available. 0 = out of stock.",
    )

    delivery_charge = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=charge_validators,
    )

    is_customisable = models.BooleanField(
        default=False,
        help_text="Customers may ask for changes (size, colour, text…) and get a quotation.",
    )

    customisation_details = models.TextField(blank=True, max_length=1000)

    preparation_days = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MaxValueValidator(365)],
        help_text="Days needed to make or prepare the product.",
    )

    class Meta:
        verbose_name_plural = "product details"


class ServiceDetails(models.Model):
    class PricingUnit(models.TextChoices):
        FIXED = "FIXED", "Fixed price"
        PER_HOUR = "PER_HOUR", "Per hour"
        PER_DAY = "PER_DAY", "Per day"

    listing = models.OneToOneField(
        Listing,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="service",
    )

    pricing_unit = models.CharField(
        max_length=10,
        choices=PricingUnit.choices,
        default=PricingUnit.FIXED,
    )

    travel_charge = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=charge_validators,
    )

    expected_duration = models.CharField(
        max_length=60,
        blank=True,
        help_text='e.g. "2–3 hours" or "1 week".',
    )

    experience_years = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MaxValueValidator(60)],
    )

    class Meta:
        verbose_name_plural = "service details"


def listing_image_path(instance, filename):
    return f"listings/{instance.listing_id}/{filename}"


class ListingImage(BaseModel):
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to=listing_image_path)
    thumbnail = models.ImageField(upload_to=listing_image_path)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "created_at"]
