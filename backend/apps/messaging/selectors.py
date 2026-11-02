from django.db.models import Count, F, Q

from .models import Conversation


def conversations_for(user):
    """Every conversation the user takes part in, as customer or as creator, with unread counts."""
    not_mine = ~Q(messages__sender=user)
    customer_unread = Q(customer_read_at__isnull=True) | Q(messages__created_at__gt=F("customer_read_at"))
    creator_unread = Q(creator_read_at__isnull=True) | Q(messages__created_at__gt=F("creator_read_at"))
    return (
        Conversation.objects.filter(Q(customer=user) | Q(creator__user=user))
        .select_related("customer", "creator__user")
        .annotate(
            customer_unread=Count("messages", filter=not_mine & customer_unread),
            creator_unread=Count("messages", filter=not_mine & creator_unread),
        )
        .order_by(F("last_message_at").desc(nulls_last=True), "-created_at")
    )


def unread_for(conversation, user):
    if conversation.customer_id == user.pk:
        return conversation.customer_unread
    return conversation.creator_unread


def total_unread(user):
    return sum(unread_for(conversation, user) for conversation in conversations_for(user))
