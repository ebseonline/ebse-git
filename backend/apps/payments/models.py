from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import BaseModel


class PlatformFee(BaseModel):
    """EBSE's fee per successful order (master doc §24). Edited by staff in Django Admin.

    Only the newest row counts. It is copied onto each order at checkout, so changing it never
    alters existing orders. The customer pays it, as its own line (owner decisions 2 and 3).
    """

    amount = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("10000"))],
        help_text="Fixed fee in rupees added to every order.",
    )
    note = models.CharField(max_length=200, blank=True, help_text="Why it was set or changed (staff only).")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"₹{self.amount} per order"


class Payment(BaseModel):
    """One payment attempt for an order. Provider-independent: provider-specific code lives in
    apps.payments.providers. Until EBSE chooses a provider, only the test ("mock") provider exists
    and no real money moves (owner decision 7)."""

    class Status(models.TextChoices):
        CREATED = "CREATED", "Started"
        SUCCEEDED = "SUCCEEDED", "Succeeded"
        FAILED = "FAILED", "Failed"
        REFUNDED = "REFUNDED", "Refunded"

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payments")
    provider = models.CharField(max_length=20)
    provider_reference = models.CharField(max_length=100, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CREATED, db_index=True)
    failure_reason = models.CharField(max_length=300, blank=True)
    payload = models.JSONField(default=dict, blank=True, help_text="Raw provider data, for support.")
    completed_at = models.DateTimeField(null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["order"],
                condition=models.Q(status="SUCCEEDED"),
                name="payments_one_success_per_order",
            ),
        ]

    def __str__(self):
        return f"{self.provider} {self.amount} {self.currency} ({self.status})"

    @property
    def is_test(self):
        return self.provider == "mock"
