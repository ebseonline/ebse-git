from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel

DEFAULT_VALID_DAYS = 7
MAX_VALID_DAYS = 30
MAX_LINES = 10


class Quotation(BaseModel):
    """A creator's structured price for a request (master doc §19, Appendix A).

    One quotation per creator per request; there are no counter-offers or revisions.
    """

    class Status(models.TextChoices):
        SENT = "SENT", "Waiting for the customer"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"
        CLOSED = "CLOSED", "Closed"  # the request was closed or another quotation was accepted

    requirement = models.ForeignKey(
        "requirements.Requirement",
        on_delete=models.PROTECT,
        related_name="quotations",
    )
    creator = models.ForeignKey(
        "creators.CreatorProfile",
        on_delete=models.PROTECT,
        related_name="quotations",
    )

    message = models.TextField(blank=True, max_length=1000)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    valid_until = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SENT, db_index=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["requirement", "creator"], name="quotations_one_per_creator_per_request"),
        ]

    def __str__(self):
        return f"{self.creator} → {self.requirement}"

    @property
    def is_expired(self):
        return self.status == self.Status.SENT and self.valid_until <= timezone.now()

    @property
    def effective_status(self):
        return "EXPIRED" if self.is_expired else self.status


class QuotationLine(models.Model):
    class Kind(models.TextChoices):
        BASE = "BASE", "Base price"
        CUSTOMISATION = "CUSTOMISATION", "Customisation"
        TRAVEL = "TRAVEL", "Travel"
        DELIVERY = "DELIVERY", "Delivery"
        OTHER = "OTHER", "Other"

    quotation = models.ForeignKey(Quotation, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=15, choices=Kind.choices)
    description = models.CharField(max_length=120, blank=True)
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("9999999.99"))],
    )
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order"]
