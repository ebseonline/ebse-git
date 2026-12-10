"""Messaging rules: who may talk to whom, contact-detail masking, read state.

- A customer can message any approved creator (except themselves).
- A creator can message the customer of a request they are allowed to see.
- Sending requires a verified email (owner decision) and, on the creator side, a creator
  profile that isn't suspended.
- Phone numbers and email addresses are hidden from the other person and flagged for staff
  (owner decision: keep deals on EBSE). Once the pair has a paid order they are shown again
  (owner decision 2026-12-10); see apps.orders.selectors.has_paid_order.
"""

import re

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status

from apps.core.exceptions import DomainError
from apps.core.notifications import notify
from apps.creators.models import CreatorProfile

from .models import MAX_MESSAGE_LENGTH, Conversation, Message

HIDDEN = "[contact details hidden]"

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+\s*(?:@|\(at\)|\[at\])\s*[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Runs of digits with common separators; masked when they contain 10+ digits (Indian mobile and
# landline numbers). Shorter runs such as dates (12-10-2026) or prices stay visible.
PHONE_PATTERN = re.compile(r"\+?\d[\d\s().\-]{6,}\d")


def mask_contact_info(text):
    """Returns (text with emails/phone numbers hidden, whether anything was hidden)."""
    found = False

    def hide_email(match):
        nonlocal found
        found = True
        return HIDDEN

    def hide_phone(match):
        nonlocal found
        if sum(ch.isdigit() for ch in match.group()) >= 10:
            found = True
            return HIDDEN
        return match.group()

    masked = EMAIL_PATTERN.sub(hide_email, text)
    masked = PHONE_PATTERN.sub(hide_phone, masked)
    return masked, found


# Participants ---------------------------------------------------------------------------------

def role_of(conversation, user):
    if conversation.customer_id == user.pk:
        return "customer"
    if conversation.creator.user_id == user.pk:
        return "creator"
    return None


def other_party(conversation, user):
    return conversation.creator.user if role_of(conversation, user) == "customer" else conversation.customer


def _require_can_send(conversation, user):
    role = role_of(conversation, user)
    if role is None:
        raise DomainError("This conversation isn't yours.", code="not_participant", status_code=status.HTTP_404_NOT_FOUND)
    if not user.is_email_verified:
        raise DomainError(
            "Please verify your email address first.",
            code="email_not_verified",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if role == "creator" and conversation.creator.approval_status == CreatorProfile.ApprovalStatus.SUSPENDED:
        raise DomainError(
            "Your creator profile is suspended, so you can't send messages as a creator.",
            code="creator_suspended",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if role == "customer" and not _creator_is_reachable(conversation.creator):
        raise DomainError(
            "This creator isn't available on EBSE right now.",
            code="creator_unavailable",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def _creator_is_reachable(creator):
    return creator.approval_status == CreatorProfile.ApprovalStatus.APPROVED and creator.user.is_active


def get_or_create_conversation(customer, creator):
    if customer.pk == creator.user_id:
        raise DomainError("You can't message yourself.", code="own_profile")
    try:
        with transaction.atomic():
            conversation, _ = Conversation.objects.get_or_create(customer=customer, creator=creator)
    except IntegrityError:  # created concurrently
        conversation = Conversation.objects.get(customer=customer, creator=creator)
    return conversation


# Sending --------------------------------------------------------------------------------------

def _clean_body(body):
    body = (body or "").strip()
    if not body:
        raise DomainError("Write a message first.", code="validation_error", errors={"body": ["Write a message first."]})
    if len(body) > MAX_MESSAGE_LENGTH:
        message = f"Messages can be up to {MAX_MESSAGE_LENGTH} characters."
        raise DomainError(message, code="validation_error", errors={"body": [message]})
    return body


@transaction.atomic
def post_message(
    conversation, sender, body, *, kind=Message.Kind.TEXT, listing=None, requirement=None, quotation=None, order=None
):
    """Stores a message (masked for the other participant) and updates the thread."""
    visible, found = mask_contact_info(body)
    is_first = not conversation.messages.exists()
    message = Message.objects.create(
        conversation=conversation,
        sender=sender,
        kind=kind,
        body=body,
        visible_body=visible,
        contains_contact_info=found,
        listing=listing,
        requirement=requirement,
        quotation=quotation,
        order=order,
    )
    now = message.created_at
    conversation.last_message_at = now
    # Sending a message means you've read the thread up to here.
    read_field = "customer_read_at" if role_of(conversation, sender) == "customer" else "creator_read_at"
    setattr(conversation, read_field, now)
    conversation.save(update_fields=["last_message_at", read_field, "updated_at"])

    if is_first and kind == Message.Kind.TEXT:
        recipient = other_party(conversation, sender)
        notify(
            recipient,
            subject="You have a new message",
            lines=["Someone started a conversation with you on EBSE."],
            path=f"/messages/{conversation.pk}",
        )
    return message


def send_text(conversation, sender, body, *, listing=None):
    _require_can_send(conversation, sender)
    return post_message(conversation, sender, _clean_body(body), listing=listing)


def start_as_customer(customer, creator, body, *, listing=None):
    """A customer contacts a creator (e.g. "Message creator" on a listing)."""
    if not _creator_is_reachable(creator):
        raise DomainError(
            "This creator isn't available on EBSE right now.",
            code="creator_unavailable",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    conversation = get_or_create_conversation(customer, creator)
    send_text(conversation, customer, body, listing=listing)
    return conversation


def start_as_creator(creator, requirement, body):
    """A creator asks the customer of a request a question."""
    conversation = get_or_create_conversation(requirement.customer, creator)
    _require_can_send(conversation, creator.user)
    post_message(conversation, creator.user, _clean_body(body), requirement=requirement)
    return conversation


def post_event(customer, creator, sender, kind, text, **context):
    """A system-style entry (request sent, quotation sent/accepted…) in the pair's thread."""
    conversation = get_or_create_conversation(customer, creator)
    return post_message(conversation, sender, text, kind=kind, **context)


# Read state -----------------------------------------------------------------------------------

def mark_read(conversation, user):
    role = role_of(conversation, user)
    if role is None:
        return
    field = f"{role}_read_at"
    setattr(conversation, field, timezone.now())
    conversation.save(update_fields=[field, "updated_at"])
