"""Cart, checkout and order lifecycle rules (owner decisions 2026-12-10).

1. One creator per checkout. The cart may hold products from several creators; each checkout
   (and each order) is for one creator.
2/3. EBSE's fee (payments.PlatformFee, editable in Admin) is copied onto each order and paid by
   the customer as its own line.
4. The creator marks the order delivered/ready; the customer confirms completion. A delivered
   order completes by itself after AUTO_COMPLETE_DAYS.
5. Either side can cancel before work starts (a paid order is refunded). After that they report
   a problem and EBSE staff resolve it in Django Admin.
6. An address is asked for only when the creator delivers, couriers or travels to the customer.
7. Test payments only (apps.payments).
8. Contact details are shared only once the order is paid.

Placing an order needs a verified email. Prices come from the listing (or the accepted
quotation) at checkout; the backend computes every amount.
"""

import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import status

from apps.catalog import selectors as catalog_selectors
from apps.catalog.models import ProductDetails, ServiceDetails
from apps.core.exceptions import DomainError, InvalidStatusTransition
from apps.core.notifications import notify
from apps.creators.models import CreatorProfile
from apps.messaging import services as messaging
from apps.messaging.models import Message
from apps.payments import services as payments
from apps.quotations.models import Quotation

from .models import (
    ADDRESS_FULFILMENT,
    AUTO_COMPLETE_DAYS,
    MAX_CART_ITEMS,
    MAX_QUANTITY,
    Cart,
    CartItem,
    Fulfilment,
    Order,
    OrderLine,
    OrderStatusEvent,
)

Status = Order.Status
UNIT_LABEL = {ServiceDetails.PricingUnit.PER_HOUR: "hour", ServiceDetails.PricingUnit.PER_DAY: "day"}
NUMBER_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L


def _error(field_name, message, code="validation_error"):
    return DomainError(message, code=code, errors={field_name: [message]})


def _rupees(amount):
    return f"₹{amount:,.2f}".replace(".00", "")


# Who may order ---------------------------------------------------------------------------------

def _require_verified(user):
    if not user.is_email_verified:
        raise DomainError(
            "Please verify your email address before placing an order.",
            code="email_not_verified",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def _require_orderable_creator(customer, creator, *, accepting=True):
    if creator.user_id == customer.pk:
        raise DomainError("You can't order from yourself.", code="own_listing")
    if creator.approval_status != CreatorProfile.ApprovalStatus.APPROVED or not creator.user.is_active:
        raise DomainError(
            "This creator isn't available on EBSE right now.",
            code="creator_unavailable",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if accepting and not creator.is_accepting_orders:
        raise DomainError(
            "This creator isn't accepting orders right now.",
            code="not_accepting_orders",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def _public_listing(listing):
    """The listing as the public sees it, or a 404-style error when it is no longer available."""
    found = catalog_selectors.public_listings().filter(pk=listing.pk).first()
    if found is None:
        raise DomainError(
            f"“{listing.title}” is no longer available.",
            code="listing_unavailable",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return found


def _check_quantity(listing, quantity):
    if quantity < 1 or quantity > MAX_QUANTITY:
        raise _error("quantity", f"Choose a quantity between 1 and {MAX_QUANTITY}.")
    if listing.is_product:
        stock = listing.product.quantity
        if stock == 0:
            raise _error("quantity", f"“{listing.title}” is out of stock.", code="out_of_stock")
        if quantity > stock:
            raise _error("quantity", f"Only {stock} of “{listing.title}” available.", code="out_of_stock")
    elif listing.service.pricing_unit == ServiceDetails.PricingUnit.FIXED and quantity != 1:
        raise _error("quantity", "This service is booked once per order.")


# Cart ------------------------------------------------------------------------------------------

def get_cart(customer):
    cart, _ = Cart.objects.get_or_create(customer=customer)
    return cart


@transaction.atomic
def add_to_cart(customer, listing, quantity=1):
    listing = _public_listing(listing)
    if not listing.is_product:
        raise DomainError("Services are booked directly with “Book now”.", code="not_a_product")
    _require_orderable_creator(customer, listing.creator)
    cart = get_cart(customer)
    item = cart.items.select_for_update().filter(listing=listing).first()
    new_quantity = (item.quantity if item else 0) + quantity
    _check_quantity(listing, new_quantity)
    if item:
        item.quantity = new_quantity
        item.save(update_fields=["quantity", "updated_at"])
        return item
    if cart.items.count() >= MAX_CART_ITEMS:
        raise DomainError(f"Your cart can hold up to {MAX_CART_ITEMS} products.", code="cart_full")
    return CartItem.objects.create(cart=cart, listing=listing, quantity=quantity)


def update_cart_item(item, quantity):
    _check_quantity(_public_listing(item.listing), quantity)
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    return item


def remove_cart_item(item):
    item.delete()


# Checkout --------------------------------------------------------------------------------------

@dataclass
class Draft:
    """An order before it is saved: what checkout shows and what placing an order stores."""

    customer: object
    creator: CreatorProfile
    lines: list = field(default_factory=list)
    fulfilment_options: list = field(default_factory=list)
    fulfilment: str | None = None
    quotation: Quotation | None = None
    cart_items: list = field(default_factory=list)
    platform_fee: Decimal = Decimal("0")

    @property
    def subtotal(self):
        return sum((line["amount"] for line in self.lines), Decimal("0"))

    @property
    def total(self):
        return self.subtotal + self.platform_fee


def _item_line(listing, quantity):
    return {
        "kind": OrderLine.Kind.ITEM,
        "listing": listing,
        "description": listing.title,
        "unit_price": listing.price,
        "quantity": quantity,
        "unit_label": "" if listing.is_product else UNIT_LABEL.get(listing.service.pricing_unit, ""),
        "amount": listing.price * quantity,
    }


def _charge_line(kind, description, amount):
    return {
        "kind": kind,
        "listing": None,
        "description": description,
        "unit_price": amount,
        "quantity": 1,
        "unit_label": "",
        "amount": amount,
    }


def _listing_draft(customer, creator, items, fulfilment):
    """items: [(listing, quantity)] from one creator."""
    lines, options = [], None
    for listing, quantity in items:
        _check_quantity(listing, quantity)
        lines.append(_item_line(listing, quantity))
        listing_options = set(listing.fulfilment_options)
        options = listing_options if options is None else options & listing_options
    draft = Draft(customer=customer, creator=creator, lines=lines, fulfilment_options=_ordered(options or set()))
    if not draft.fulfilment_options:
        raise DomainError(
            "These products have no delivery option in common. Order them separately.",
            code="no_common_fulfilment",
        )
    if not fulfilment and len(draft.fulfilment_options) == 1:
        fulfilment = draft.fulfilment_options[0]  # nothing to choose
    if fulfilment:
        _choose(draft, fulfilment)
        # One delivery (or trip) per order: the highest charge among the items applies.
        if fulfilment in (Fulfilment.CREATOR_DELIVERY, Fulfilment.COURIER):
            charges = [l.product.delivery_charge for l, _ in items if l.is_product and l.product.delivery_charge]
            if charges:
                draft.lines.append(_charge_line(OrderLine.Kind.DELIVERY, "Delivery", max(charges)))
        if fulfilment == Fulfilment.CREATOR_TRAVEL:
            charges = [l.service.travel_charge for l, _ in items if not l.is_product and l.service.travel_charge]
            if charges:
                draft.lines.append(_charge_line(OrderLine.Kind.TRAVEL, "Travel", max(charges)))
    return draft


def _ordered(options):
    return [choice for choice in Fulfilment.values if choice in options]


def _choose(draft, fulfilment):
    if fulfilment not in draft.fulfilment_options:
        raise _error("fulfilment", "Choose one of the options this creator offers.")
    draft.fulfilment = fulfilment


def draft_for_listing(customer, listing, quantity, fulfilment=None):
    """“Buy now” on a product or “Book now” on a service."""
    listing = _public_listing(listing)
    _require_orderable_creator(customer, listing.creator)
    return _listing_draft(customer, listing.creator, [(listing, quantity)], fulfilment)


def draft_for_cart(customer, creator, fulfilment=None):
    """Checkout of the cart's products from one creator."""
    _require_orderable_creator(customer, creator)
    cart_items = list(
        get_cart(customer).items.filter(listing__creator=creator).select_related("listing")
    )
    if not cart_items:
        raise DomainError("Your cart has nothing from this creator.", code="cart_empty")
    items = [(_public_listing(item.listing), item.quantity) for item in cart_items]
    draft = _listing_draft(customer, creator, items, fulfilment)
    draft.cart_items = cart_items
    return draft


def _quotation_options(quotation):
    requirement = quotation.requirement
    if requirement.target_listing_id:
        options = set(requirement.target_listing.fulfilment_options)
    else:
        creator = quotation.creator
        options = {
            name
            for name, enabled in (
                (Fulfilment.PICKUP, creator.offers_pickup),
                (Fulfilment.CREATOR_DELIVERY, creator.offers_creator_delivery),
                (Fulfilment.CREATOR_TRAVEL, creator.offers_creator_travel),
                (Fulfilment.COURIER, creator.offers_courier),
            )
            if enabled
        }
        if requirement.is_remote_ok:
            options.add(Fulfilment.ONLINE)
    return _ordered(options) or list(Fulfilment.values)


def draft_for_quotation(customer, quotation, fulfilment=None):
    """Order the accepted quotation: its lines and total, as quoted."""
    if quotation.requirement.customer_id != customer.pk:
        raise DomainError("This quotation isn't for you.", code="not_owner", status_code=status.HTTP_404_NOT_FOUND)
    if quotation.status != Quotation.Status.ACCEPTED:
        raise InvalidStatusTransition("Only an accepted quotation can be ordered.")
    if quotation.orders.exclude(status=Status.CANCELLED).exists():
        raise DomainError(
            "You have already placed an order for this quotation.",
            code="already_ordered",
            status_code=status.HTTP_409_CONFLICT,
        )
    # The creator already agreed to this price, so a paused "accepting orders" switch doesn't block it.
    _require_orderable_creator(customer, quotation.creator, accepting=False)
    lines = [
        {
            "kind": line.kind,
            "listing": None,
            "description": line.description or line.get_kind_display(),
            "unit_price": line.amount,
            "quantity": 1,
            "unit_label": "",
            "amount": line.amount,
        }
        for line in quotation.lines.all()
    ]
    if lines:
        lines[0]["listing"] = quotation.requirement.target_listing
    draft = Draft(
        customer=customer,
        creator=quotation.creator,
        lines=lines,
        fulfilment_options=_quotation_options(quotation),
        quotation=quotation,
    )
    if not fulfilment and len(draft.fulfilment_options) == 1:
        fulfilment = draft.fulfilment_options[0]
    if fulfilment:
        _choose(draft, fulfilment)
    return draft


def prepare(customer, *, listing=None, quantity=1, creator=None, quotation=None, fulfilment=None):
    """The checkout summary (lines, charges, fee, total) for exactly one source."""
    _require_verified(customer)
    if listing is not None:
        draft = draft_for_listing(customer, listing, quantity, fulfilment)
    elif creator is not None:
        draft = draft_for_cart(customer, creator, fulfilment)
    elif quotation is not None:
        draft = draft_for_quotation(customer, quotation, fulfilment)
    else:
        raise _error("listing", "Choose what to order.")
    draft.platform_fee = payments.current_platform_fee()
    return draft


def _clean_address(fulfilment, checkout):
    values = {key: (checkout.get(key) or "").strip() for key in ("contact_name", "contact_phone", "address_line", "area", "city", "pincode")}
    if fulfilment not in ADDRESS_FULFILMENT:
        return dict.fromkeys(values, "")
    errors = {}
    for key, label in (("contact_name", "your name"), ("address_line", "the address"), ("city", "the city")):
        if not values[key]:
            errors[key] = [f"Enter {label}."]
    digits = "".join(ch for ch in values["contact_phone"] if ch.isdigit())
    if len(digits) < 10:
        errors["contact_phone"] = ["Enter a 10-digit phone number."]
    if not (values["pincode"].isdigit() and len(values["pincode"]) == 6):
        errors["pincode"] = ["Enter a 6-digit pincode."]
    if errors:
        raise DomainError("Please correct the errors below.", code="validation_error", errors=errors)
    return values


def _new_number():
    return "EB" + "".join(secrets.choice(NUMBER_ALPHABET) for _ in range(8))


@transaction.atomic
def place_order(customer, *, checkout, **source):
    """Save the order (awaiting payment). `checkout` holds fulfilment, address and note."""
    fulfilment = checkout.get("fulfilment")
    if not fulfilment:
        raise _error("fulfilment", "Choose how you'd like to receive it.")
    draft = prepare(customer, fulfilment=fulfilment, **source)
    address = _clean_address(fulfilment, checkout)
    if draft.total <= 0:
        raise _error("listing", "The order total must be more than ₹0.")

    try:
        with transaction.atomic():
            order = Order.objects.create(
                number=_new_number(),
                customer=customer,
                creator=draft.creator,
                quotation=draft.quotation,
                fulfilment=fulfilment,
                note=(checkout.get("note") or "").strip()[:1000],
                subtotal=draft.subtotal,
                platform_fee=draft.platform_fee,
                total=draft.total,
                **address,
            )
    except IntegrityError:  # another order for the same quotation was placed at the same moment
        raise DomainError(
            "You have already placed an order for this quotation.",
            code="already_ordered",
            status_code=status.HTTP_409_CONFLICT,
        )
    OrderLine.objects.bulk_create(OrderLine(order=order, sort_order=i, **line) for i, line in enumerate(draft.lines))
    _record(order, "", Status.AWAITING_PAYMENT, customer)
    if draft.cart_items:
        CartItem.objects.filter(pk__in=[item.pk for item in draft.cart_items]).delete()
    return order


# Lifecycle -------------------------------------------------------------------------------------

def lock(order):
    return Order.objects.select_for_update().select_related("customer", "creator__user").get(pk=order.pk)


def _record(order, from_status, to_status, actor, note=""):
    OrderStatusEvent.objects.create(order=order, from_status=from_status, to_status=to_status, actor=actor, note=note[:300])


def _move(order, to_status, actor, *, note="", stamp=None, extra_fields=()):
    from_status = order.status
    order.status = to_status
    fields = ["status", "updated_at", *extra_fields]
    if stamp:
        setattr(order, stamp, timezone.now())
        fields.append(stamp)
    order.save(update_fields=fields)
    _record(order, from_status, to_status, actor, note)


def _post(order, sender, text):
    """Keep the customer–creator conversation up to date (like quotations do)."""
    messaging.post_event(order.customer, order.creator, sender, Message.Kind.ORDER, text, order=order)


def _role(order, user):
    if order.customer_id == user.pk:
        return "customer"
    if order.creator.user_id == user.pk:
        return "creator"
    return None


def _require_role(order, user, role):
    if _role(order, user) != role:
        raise DomainError("This order isn't yours.", code="not_owner", status_code=status.HTTP_404_NOT_FOUND)


def _require_status(order, allowed, message):
    if order.status not in allowed:
        raise InvalidStatusTransition(message)


def _path(order, role):
    return f"/orders/{order.pk}" if role == "customer" else f"/creator/orders/{order.pk}"


def mark_paid(order, payment):
    """Called by apps.payments inside the payment transaction. Takes the items out of stock."""
    _require_status(order, {Status.AWAITING_PAYMENT}, "This order isn't waiting for payment.")
    for line in order.lines.filter(kind=OrderLine.Kind.ITEM, listing__listing_type="PRODUCT"):
        taken = ProductDetails.objects.filter(listing_id=line.listing_id, quantity__gte=line.quantity).update(
            quantity=F("quantity") - line.quantity
        )
        if not taken:
            raise DomainError(f"Sorry, “{line.description}” sold out before payment.", code="out_of_stock")
    _move(order, Status.PAID, order.customer, stamp="paid_at", note=f"Payment {payment.provider_reference}")
    _post(order, order.customer, f"Order {order.number} paid: {_rupees(order.total)}")
    notify(
        order.creator.user,
        subject=f"New order {order.number}",
        lines=[
            f"{order.customer.first_name or 'A customer'} ordered from you and paid {_rupees(order.subtotal)} (plus EBSE's fee).",
            "Open the order to see the details and start the work.",
        ],
        path=_path(order, "creator"),
        action="View order",
    )
    notify(
        order.customer,
        subject=f"Order {order.number} confirmed",
        lines=[
            f"Thank you! You paid {_rupees(order.total)} to {order.creator.display_name}.",
            "We'll email you when the creator starts and when it is ready.",
        ],
        path=_path(order, "customer"),
        action="View order",
    )


def _restore_stock(order):
    for line in order.lines.filter(kind=OrderLine.Kind.ITEM, listing__listing_type="PRODUCT"):
        ProductDetails.objects.filter(listing_id=line.listing_id).update(quantity=F("quantity") + line.quantity)


@transaction.atomic
def start_work(order, user):
    order = lock(order)
    _require_role(order, user, "creator")
    _require_status(order, {Status.PAID}, "Only a paid order can be started.")
    _move(order, Status.IN_PROGRESS, user, stamp="started_at")
    _post(order, user, f"Order {order.number}: work has started")
    notify(
        order.customer,
        subject=f"Order {order.number} is in progress",
        lines=[f"{order.creator.display_name} has started on your order."],
        path=_path(order, "customer"),
        action="View order",
    )
    return order


@transaction.atomic
def mark_delivered(order, user):
    order = lock(order)
    _require_role(order, user, "creator")
    _require_status(order, {Status.IN_PROGRESS}, "Start the order before marking it delivered.")
    _move(order, Status.DELIVERED, user, stamp="delivered_at")
    _post(order, user, f"Order {order.number} is delivered / ready")
    notify(
        order.customer,
        subject=f"Order {order.number} is delivered / ready",
        lines=[
            f"{order.creator.display_name} marked your order as delivered or ready.",
            "Please confirm it is complete, or report a problem. "
            f"If you do nothing, it completes automatically after {AUTO_COMPLETE_DAYS} days.",
        ],
        path=_path(order, "customer"),
        action="Confirm or report",
    )
    return order


def _completed(order, actor, note=""):
    _move(order, Status.COMPLETED, actor, stamp="completed_at", note=note)
    notify(
        order.creator.user,
        subject=f"Order {order.number} is complete",
        lines=[note or "The customer confirmed the order is complete. Well done!"],
        path=_path(order, "creator"),
        action="View order",
    )


@transaction.atomic
def confirm_completed(order, user):
    order = lock(order)
    _require_role(order, user, "customer")
    _require_status(order, {Status.DELIVERED}, "The creator hasn't marked this order delivered yet.")
    _completed(order, user)
    _post(order, user, f"Order {order.number} completed")
    return order


@transaction.atomic
def cancel(order, user, reason=""):
    order = lock(order)
    role = _role(order, user)
    # Creators only see (and so only cancel) orders once they are paid.
    if role is None or (role == "creator" and order.paid_at is None):
        raise DomainError("This order isn't yours.", code="not_owner", status_code=status.HTTP_404_NOT_FOUND)
    _require_status(
        order,
        {Status.AWAITING_PAYMENT, Status.PAID},
        "Work has started, so this order can't be cancelled. Report a problem instead.",
    )
    reason = (reason or "").strip()[:300]
    was_paid = order.status == Status.PAID
    order.cancel_reason = reason
    _move(order, Status.CANCELLED, user, stamp="cancelled_at", note=reason, extra_fields=["cancel_reason"])
    if was_paid:
        payments.refund(order)
        _restore_stock(order)
        _post(order, user, f"Order {order.number} cancelled by the {role}")
        other = order.creator.user if role == "customer" else order.customer
        other_role = "creator" if role == "customer" else "customer"
        lines = [f"Order {order.number} was cancelled by the {role}."]
        if reason:
            lines.append(f"Reason: {reason}")
        lines.append("The payment is refunded to the customer.")
        notify(other, subject=f"Order {order.number} cancelled", lines=lines, path=_path(order, other_role), action="View order")
    return order


@transaction.atomic
def report_problem(order, user, note):
    order = lock(order)
    role = _role(order, user)
    if role is None:
        raise DomainError("This order isn't yours.", code="not_owner", status_code=status.HTTP_404_NOT_FOUND)
    _require_status(
        order,
        {Status.IN_PROGRESS, Status.DELIVERED},
        "You can report a problem once work has started and before the order is complete.",
    )
    note = (note or "").strip()
    if not note:
        raise _error("note", "Tell us what went wrong.")
    order.problem_note = note[:1000]
    _move(order, Status.PROBLEM_REPORTED, user, note=note, extra_fields=["problem_note"])
    _post(order, user, f"Order {order.number}: a problem was reported to EBSE")
    other = order.creator.user if role == "customer" else order.customer
    other_role = "creator" if role == "customer" else "customer"
    notify(
        other,
        subject=f"Problem reported on order {order.number}",
        lines=[f"The {role} reported a problem with order {order.number}. EBSE will look into it and contact you."],
        path=_path(order, other_role),
        action="View order",
    )
    for staff in get_user_model().objects.filter(is_staff=True, is_active=True):
        notify(
            staff,
            subject=f"Problem reported on order {order.number}",
            lines=[f"Reported by the {role}: {note[:300]}", "Resolve it in Django Admin → Orders."],
            path=None,
        )
    return order


# Staff resolution (Django Admin) ---------------------------------------------------------------

@transaction.atomic
def resolve_completed(order, staff, note=""):
    order = lock(order)
    _require_status(order, {Status.PROBLEM_REPORTED}, "Only orders with a reported problem are resolved by staff.")
    _completed(order, staff, note or "Resolved by EBSE: marked complete.")
    notify(order.customer, subject=f"Order {order.number} resolved", lines=[note or "EBSE marked your order complete."], path=_path(order, "customer"))
    return order


@transaction.atomic
def resolve_cancel_and_refund(order, staff, note=""):
    order = lock(order)
    _require_status(order, {Status.PROBLEM_REPORTED}, "Only orders with a reported problem are resolved by staff.")
    order.cancel_reason = (note or "Cancelled by EBSE after a reported problem.")[:300]
    _move(order, Status.CANCELLED, staff, stamp="cancelled_at", note=order.cancel_reason, extra_fields=["cancel_reason"])
    payments.refund(order)
    for user, role in ((order.customer, "customer"), (order.creator.user, "creator")):
        notify(
            user,
            subject=f"Order {order.number} cancelled by EBSE",
            lines=[order.cancel_reason, "The payment is refunded to the customer."],
            path=_path(order, role),
        )
    return order


def complete_overdue(queryset=None):
    """Delivered orders the customer hasn't confirmed within AUTO_COMPLETE_DAYS complete by
    themselves. Run by `manage.py complete_overdue_orders` and whenever orders are listed."""
    cutoff = timezone.now() - timedelta(days=AUTO_COMPLETE_DAYS)
    due = (queryset if queryset is not None else Order.objects).filter(status=Status.DELIVERED, delivered_at__lte=cutoff)
    count = 0
    for order in due.values_list("pk", flat=True):
        with transaction.atomic():
            locked = Order.objects.select_for_update().select_related("creator__user").get(pk=order)
            if locked.status == Status.DELIVERED:
                _completed(locked, None, f"Completed automatically {AUTO_COMPLETE_DAYS} days after delivery.")
                count += 1
    return count


def allowed_actions(order, user):
    """What this user can do next. The API enforces the same rules; this only drives buttons."""
    role = _role(order, user)
    actions = []
    if role == "customer":
        if order.status == Status.AWAITING_PAYMENT:
            actions.append("pay")
        if order.status == Status.DELIVERED:
            actions.append("complete")
    if role == "creator":
        if order.status == Status.PAID:
            actions.append("start")
        if order.status == Status.IN_PROGRESS:
            actions.append("deliver")
    if (role == "customer" and order.status in (Status.AWAITING_PAYMENT, Status.PAID)) or (
        role == "creator" and order.status == Status.PAID
    ):
        actions.append("cancel")
    if role and order.status in (Status.IN_PROGRESS, Status.DELIVERED):
        actions.append("report_problem")
    return actions
