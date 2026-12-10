"""Read-side queries for orders."""

from django.db.models import Q

from .models import Order


def _with_details(queryset):
    return queryset.select_related(
        "customer", "creator__user", "quotation__requirement"
    ).prefetch_related("lines__listing", "events", "payments")


def orders_for_customer(user):
    return _with_details(Order.objects.filter(customer=user))


def orders_for_creator(profile):
    """A creator sees an order once it is paid; unpaid checkouts are the customer's business."""
    return _with_details(Order.objects.filter(creator=profile, paid_at__isnull=False))


def orders_for_user(user):
    """Orders the user can open, as the customer or as the creator."""
    return _with_details(
        Order.objects.filter(Q(customer=user) | Q(creator__user=user, paid_at__isnull=False))
    )


def has_paid_order(customer_id, creator_id):
    """Contact details are shared between a customer and a creator once they have a paid order
    that wasn't cancelled (owner decision 8)."""
    return (
        Order.objects.filter(customer_id=customer_id, creator_id=creator_id, paid_at__isnull=False)
        .exclude(status=Order.Status.CANCELLED)
        .exists()
    )
