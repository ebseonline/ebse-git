from django.conf import settings
from django.db import models

from apps.core.models import BaseModel

MAX_MESSAGE_LENGTH = 2000


class Conversation(BaseModel):
    """One thread between a customer and a creator, whatever they talk about.

    Listings, requests and quotations appear inside it as message context, so the whole
    relationship lives in one place (and stays on EBSE).
    """

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="customer_conversations",
    )
    creator = models.ForeignKey(
        "creators.CreatorProfile",
        on_delete=models.PROTECT,
        related_name="conversations",
    )

    last_message_at = models.DateTimeField(null=True, blank=True, db_index=True)
    customer_read_at = models.DateTimeField(null=True, blank=True)
    creator_read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-last_message_at", "-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["customer", "creator"], name="messaging_one_conversation_per_pair"),
        ]

    def __str__(self):
        return f"{self.customer} ↔ {self.creator}"


class Message(BaseModel):
    class Kind(models.TextChoices):
        TEXT = "TEXT", "Message"
        REQUEST = "REQUEST", "Request sent"
        QUOTATION = "QUOTATION", "Quotation sent"
        QUOTATION_ACCEPTED = "QUOTATION_ACCEPTED", "Quotation accepted"
        QUOTATION_DECLINED = "QUOTATION_DECLINED", "Quotation declined"
        QUOTATION_WITHDRAWN = "QUOTATION_WITHDRAWN", "Quotation withdrawn"
        ORDER = "ORDER", "Order update"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.TEXT)

    # `body` is exactly what was typed (visible to staff only). Participants see `visible_body`,
    # where phone numbers and email addresses are hidden to keep deals on EBSE.
    body = models.TextField(max_length=MAX_MESSAGE_LENGTH, blank=True)
    visible_body = models.TextField(blank=True)
    contains_contact_info = models.BooleanField(default=False, db_index=True)

    # Optional context shown with the message.
    listing = models.ForeignKey("catalog.Listing", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    requirement = models.ForeignKey(
        "requirements.Requirement", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    quotation = models.ForeignKey(
        "quotations.Quotation", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    order = models.ForeignKey("orders.Order", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["conversation", "created_at"])]
