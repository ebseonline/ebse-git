from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel

DEFAULT_LIFETIME_DAYS = 14


class Requirement(BaseModel):
    """An "I Need…" request from a customer (master doc §10).

    Open requests are seen by relevant approved creators, who reply with quotations.
    A request with a `target_listing` is private to that listing's creator: it is how
    "Customise this" (products) and "Request a quote" (services) work.

    Expiry is computed from `expires_at`; there is no background job.
    """

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACCEPTED = "ACCEPTED", "Quotation accepted"
        CLOSED = "CLOSED", "Closed"

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="requirements",
    )

    category = models.ForeignKey(
        "catalog.Category",
        on_delete=models.PROTECT,
        related_name="requirements",
    )

    title = models.CharField(max_length=120)
    description = models.TextField(max_length=3000)

    # Set for private requests ("Customise this" / "Request a quote").
    target_listing = models.ForeignKey(
        "catalog.Listing",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="requests",
    )
    target_creator = models.ForeignKey(
        "creators.CreatorProfile",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="direct_requests",
    )

    # Where it is needed. Approximate only (rounded like creator locations); never shown publicly.
    area = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=6, blank=True)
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
    is_remote_ok = models.BooleanField(
        default=False,
        help_text="Can be done online or shipped, so creators anywhere may quote.",
    )

    needed_by = models.DateField(null=True, blank=True)
    duration = models.CharField(max_length=60, blank=True)
    budget = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("1"))],
    )

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def is_expired(self):
        return self.status == self.Status.OPEN and self.expires_at <= timezone.now()

    @property
    def is_open(self):
        return self.status == self.Status.OPEN and not self.is_expired

    @property
    def effective_status(self):
        """OPEN / ACCEPTED / CLOSED, or EXPIRED for an open request past its expiry."""
        return "EXPIRED" if self.is_expired else self.status

    @property
    def is_direct(self):
        return self.target_creator_id is not None
