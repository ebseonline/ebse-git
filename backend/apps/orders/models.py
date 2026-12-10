from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel

# Owner decisions (2026-12-10).
AUTO_COMPLETE_DAYS = 5  # a delivered order completes by itself after this many days
MAX_QUANTITY = 100
MAX_CART_ITEMS = 30


class Fulfilment(models.TextChoices):
    PICKUP = "pickup", "Pickup / at the creator's place"
    CREATOR_DELIVERY = "creator_delivery", "Delivered by the creator"
    CREATOR_TRAVEL = "creator_travel", "Creator comes to the customer"
    COURIER = "courier", "Courier"
    ONLINE = "online", "Online / remote"


# The creator needs the customer's address for these (owner decision 6; creator travel too,
# because the creator has to know where to go).
ADDRESS_FULFILMENT = {Fulfilment.CREATOR_DELIVERY, Fulfilment.CREATOR_TRAVEL, Fulfilment.COURIER}


class Cart(BaseModel):
    """One cart per customer. Items may come from several creators; checkout is per creator."""

    customer = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cart")

    def __str__(self):
        return f"Cart of {self.customer}"


class CartItem(BaseModel):
    """A product in the cart. Prices are read live from the listing; the order keeps a copy."""

    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    listing = models.ForeignKey("catalog.Listing", on_delete=models.CASCADE, related_name="+")
    quantity = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1), MaxValueValidator(MAX_QUANTITY)]
    )

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["cart", "listing"], name="orders_one_cart_item_per_listing")]


class Order(BaseModel):
    """One customer buying from one creator (owner decision 1: one creator per checkout).

    Lifecycle (master doc §21): AWAITING_PAYMENT → PAID → IN_PROGRESS → DELIVERED → COMPLETED,
    plus CANCELLED (before work starts) and PROBLEM_REPORTED (handled by EBSE staff).
    Every change goes through apps.orders.services and is recorded as an OrderStatusEvent.
    """

    class Status(models.TextChoices):
        AWAITING_PAYMENT = "AWAITING_PAYMENT", "Awaiting payment"
        PAID = "PAID", "Paid"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        DELIVERED = "DELIVERED", "Delivered / ready"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"
        PROBLEM_REPORTED = "PROBLEM_REPORTED", "Problem reported"

    number = models.CharField(max_length=16, unique=True, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    creator = models.ForeignKey("creators.CreatorProfile", on_delete=models.PROTECT, related_name="orders")
    quotation = models.ForeignKey(
        "quotations.Quotation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
        help_text="Set when the order was made from an accepted quotation.",
    )

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.AWAITING_PAYMENT, db_index=True
    )
    fulfilment = models.CharField(max_length=20, choices=Fulfilment.choices)

    # Where to deliver / travel to. Only for ADDRESS_FULFILMENT; shown to the creator after payment.
    contact_name = models.CharField(max_length=100, blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    address_line = models.CharField(max_length=200, blank=True)
    area = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=6, blank=True)

    note = models.TextField(blank=True, max_length=1000, help_text="From the customer to the creator.")

    # Money (INR). subtotal = sum of lines; total = subtotal + platform_fee. Copied at checkout,
    # so later price or fee changes never alter an existing order.
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    platform_fee = models.DecimalField(max_digits=8, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)

    paid_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)
    problem_note = models.TextField(blank=True, max_length=1000)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # One live order per accepted quotation (a cancelled one may be replaced).
            models.UniqueConstraint(
                fields=["quotation"],
                condition=Q(quotation__isnull=False) & ~Q(status="CANCELLED"),
                name="orders_one_live_order_per_quotation",
            ),
            models.CheckConstraint(
                condition=Q(total=models.F("subtotal") + models.F("platform_fee")),
                name="orders_total_is_subtotal_plus_fee",
            ),
        ]

    def __str__(self):
        return self.number

    @property
    def needs_address(self):
        return self.fulfilment in ADDRESS_FULFILMENT

    @property
    def is_paid(self):
        """Paid and not cancelled: contact details are shared from here on (owner decision 8)."""
        return self.paid_at is not None and self.status != self.Status.CANCELLED


class OrderLine(models.Model):
    """What the order is for. Items copy the listing's title and price at checkout; orders made
    from a quotation copy its lines. Delivery/travel charges are lines too."""

    class Kind(models.TextChoices):
        ITEM = "ITEM", "Item"
        BASE = "BASE", "Base price"
        CUSTOMISATION = "CUSTOMISATION", "Customisation"
        TRAVEL = "TRAVEL", "Travel"
        DELIVERY = "DELIVERY", "Delivery"
        OTHER = "OTHER", "Other"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=15, choices=Kind.choices)
    listing = models.ForeignKey(
        "catalog.Listing", on_delete=models.SET_NULL, null=True, blank=True, related_name="order_lines"
    )
    description = models.CharField(max_length=160)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    quantity = models.PositiveSmallIntegerField(default=1)
    unit_label = models.CharField(max_length=10, blank=True, help_text='"hour" / "day" for hourly or daily services.')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order"]


class OrderStatusEvent(models.Model):
    """Audit trail: every status change, who made it (null = EBSE/system) and why."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
