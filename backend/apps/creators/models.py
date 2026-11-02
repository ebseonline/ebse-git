from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils.text import slugify

from apps.core.models import BaseModel

# ~110 m at the equator: enough for distance search, too coarse to locate a home.
COORDINATE_PRECISION = Decimal("0.001")

MAX_SERVICE_RADIUS_KM = 100

# Slugs that would collide with fixed routes such as /creators/me/.
RESERVED_SLUGS = {"me"}

MAX_PORTFOLIO_ITEMS = 12


def creator_media_path(instance, filename):
    creator_id = getattr(instance, "creator_id", None) or instance.pk
    return f"creators/{creator_id}/{filename}"

pincode_validator = RegexValidator(
    regex=r"^[1-9][0-9]{5}$",
    message="Enter a valid 6-digit pincode.",
)


def round_coordinate(value):
    if value is None:
        return None
    return Decimal(str(value)).quantize(COORDINATE_PRECISION, rounding=ROUND_HALF_UP)


class CreatorProfile(BaseModel):
    class ApprovalStatus(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING_REVIEW = "PENDING_REVIEW", "Pending review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        SUSPENDED = "SUSPENDED", "Suspended"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="creator_profile",
    )

    display_name = models.CharField(
        max_length=100,
        help_text="Name or brand shown to customers.",
    )

    slug = models.SlugField(
        max_length=120,
        unique=True,
        editable=False,
    )

    bio = models.TextField(
        blank=True,
        max_length=2000,
    )

    # Public-safe location. No street address is stored.
    area = models.CharField(
        max_length=100,
        blank=True,
        help_text="Area or locality.",
    )

    city = models.CharField(
        max_length=100,
        blank=True,
    )

    pincode = models.CharField(
        max_length=6,
        blank=True,
        validators=[pincode_validator],
    )

    # Approximate (rounded on save). Never exposed publicly.
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )

    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )

    service_radius_km = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_SERVICE_RADIUS_KM)],
    )

    offers_pickup = models.BooleanField(default=False)
    offers_creator_delivery = models.BooleanField(default=False)
    offers_creator_travel = models.BooleanField(default=False)
    offers_courier = models.BooleanField(default=False)

    is_accepting_orders = models.BooleanField(
        default=True,
        help_text="Availability: whether the creator currently takes new orders.",
    )

    # Changed only through apps.creators.services.
    approval_status = models.CharField(
        max_length=20,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.DRAFT,
        db_index=True,
    )

    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    # Optional profile photo (square thumbnail used on cards and in messages).
    photo = models.ImageField(upload_to=creator_media_path, null=True, blank=True)
    photo_thumbnail = models.ImageField(upload_to=creator_media_path, null=True, blank=True)

    review_note = models.TextField(
        blank=True,
        help_text="Reason shown to the creator when rejected or suspended.",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.display_name

    @property
    def is_verified(self):
        """Approved creators carry the Verified Creator badge."""
        return self.approval_status == self.ApprovalStatus.APPROVED

    @property
    def fulfilment_options(self):
        return [
            name
            for name, enabled in (
                ("pickup", self.offers_pickup),
                ("creator_delivery", self.offers_creator_delivery),
                ("creator_travel", self.offers_creator_travel),
                ("courier", self.offers_courier),
            )
            if enabled
        ]

    def save(self, *args, **kwargs):
        self.latitude = round_coordinate(self.latitude)
        self.longitude = round_coordinate(self.longitude)
        if not self.slug:
            self.slug = self._unique_slug()
        super().save(*args, **kwargs)

    def _unique_slug(self):
        base = slugify(self.display_name)[:100] or "creator"
        slug, n = base, 2
        while slug in RESERVED_SLUGS or CreatorProfile.objects.filter(slug=slug).exists():
            slug = f"{base}-{n}"
            n += 1
        return slug


class PortfolioItem(BaseModel):
    """A photo of past work shown on the creator's public profile (master doc §15)."""

    creator = models.ForeignKey(CreatorProfile, on_delete=models.CASCADE, related_name="portfolio")
    image = models.ImageField(upload_to=creator_media_path)
    thumbnail = models.ImageField(upload_to=creator_media_path)
    caption = models.CharField(max_length=140, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "created_at"]
