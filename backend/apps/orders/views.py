from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog import selectors as catalog_selectors
from apps.core.permissions import IsCreator, get_creator_profile
from apps.payments import services as payments

from . import selectors, services
from .models import CartItem
from .serializers import (
    CancelSerializer,
    CartItemCreateSerializer,
    CartItemSerializer,
    CartItemUpdateSerializer,
    CheckoutSourceSerializer,
    CheckoutSummarySerializer,
    OrderSerializer,
    PlaceOrderSerializer,
    ProblemSerializer,
    TestPaymentSerializer,
)

CartGroupSerializer = inline_serializer(
    "CartGroup",
    {
        "creator": serializers.DictField(),
        "items": CartItemSerializer(many=True),
        "subtotal": serializers.DecimalField(max_digits=12, decimal_places=2),
    },
)
CartSerializer = inline_serializer(
    "Cart", {"groups": CartGroupSerializer, "item_count": serializers.IntegerField()}
)


def cart_response(request):
    """The cart grouped by creator: each group is checked out separately (decision 1)."""
    cart = services.get_cart(request.user)
    items = list(
        cart.items.select_related("listing__creator", "listing__product").prefetch_related("listing__images")
    )
    available_ids = set(
        catalog_selectors.public_listings()
        .filter(pk__in=[item.listing_id for item in items], creator__is_accepting_orders=True)
        .values_list("pk", flat=True)
    )
    context = {"request": request, "available_ids": available_ids}
    groups = {}
    for item in items:
        creator = item.listing.creator
        group = groups.setdefault(
            creator.pk,
            {"creator": {"slug": creator.slug, "display_name": creator.display_name}, "items": [], "subtotal": 0},
        )
        group["items"].append(CartItemSerializer(item, context=context).data)
        group["subtotal"] += item.listing.price * item.quantity
    data = [{**group, "subtotal": f"{group['subtotal']:.2f}"} for group in groups.values()]
    return Response({"groups": data, "item_count": sum(item.quantity for item in items)})


class CartView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=CartSerializer)
    def get(self, request):
        return cart_response(request)


class CartItemsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=CartItemCreateSerializer, responses={201: CartSerializer})
    def post(self, request):
        serializer = CartItemCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.add_to_cart(request.user, serializer.validated_data["listing"], serializer.validated_data["quantity"])
        response = cart_response(request)
        response.status_code = status.HTTP_201_CREATED
        return response


class CartItemView(APIView):
    permission_classes = (IsAuthenticated,)

    def get_item(self, request, pk):
        return get_object_or_404(CartItem.objects.select_related("listing"), pk=pk, cart__customer=request.user)

    @extend_schema(request=CartItemUpdateSerializer, responses=CartSerializer)
    def patch(self, request, pk):
        serializer = CartItemUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.update_cart_item(self.get_item(request, pk), serializer.validated_data["quantity"])
        return cart_response(request)

    @extend_schema(responses=CartSerializer)
    def delete(self, request, pk):
        services.remove_cart_item(self.get_item(request, pk))
        return cart_response(request)


class CheckoutView(APIView):
    """What the order would be: lines, delivery/travel charges, EBSE's fee and the total.
    Nothing is saved. Send `fulfilment` to include its charges."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(request=CheckoutSourceSerializer, responses=CheckoutSummarySerializer)
    def post(self, request):
        serializer = CheckoutSourceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        draft = services.prepare(
            request.user, fulfilment=serializer.validated_data.get("fulfilment"), **serializer.order_source()
        )
        return Response(CheckoutSummarySerializer(draft, context={"request": request}).data)


def order_response(request, order, status_code=status.HTTP_200_OK):
    order = get_object_or_404(selectors.orders_for_user(request.user), pk=order.pk)
    return Response(OrderSerializer(order, context={"request": request}).data, status=status_code)


class OrderListView(APIView):
    """GET: my orders as a customer. POST: place an order (it then waits for payment)."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=OrderSerializer(many=True))
    def get(self, request):
        orders = selectors.orders_for_customer(request.user)
        services.complete_overdue(orders)
        return Response(OrderSerializer(orders, many=True, context={"request": request}).data)

    @extend_schema(request=PlaceOrderSerializer, responses={201: OrderSerializer})
    def post(self, request):
        serializer = PlaceOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = services.place_order(request.user, checkout=serializer.checkout(), **serializer.order_source())
        return order_response(request, order, status.HTTP_201_CREATED)


class ReceivedOrdersView(APIView):
    """Paid orders for the creator, newest first."""

    permission_classes = (IsAuthenticated, IsCreator)

    @extend_schema(responses=OrderSerializer(many=True))
    def get(self, request):
        orders = selectors.orders_for_creator(get_creator_profile(request.user))
        services.complete_overdue(orders)
        return Response(OrderSerializer(orders, many=True, context={"request": request}).data)


class OrderDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=OrderSerializer)
    def get(self, request, pk):
        order = get_object_or_404(selectors.orders_for_user(request.user), pk=pk)
        if services.complete_overdue(selectors.orders_for_user(request.user).filter(pk=pk)):
            order.refresh_from_db()
        return order_response(request, order)


class OrderActionView(APIView):
    permission_classes = (IsAuthenticated,)
    action_name = ""
    request_serializer = None

    def post(self, request, pk):
        order = get_object_or_404(selectors.orders_for_user(request.user), pk=pk)
        kwargs = {}
        if self.request_serializer is not None:
            serializer = self.request_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            kwargs = serializer.validated_data
        getattr(services, self.action_name)(order, request.user, **kwargs)
        return order_response(request, order)


def action_view(name, serializer=None, doc=""):
    view = type(
        f"{name.title().replace('_', '')}OrderView",
        (OrderActionView,),
        {"action_name": name, "request_serializer": serializer, "__doc__": doc},
    )
    view.post = extend_schema(request=serializer, responses=OrderSerializer)(view.post)
    return view


StartOrderView = action_view("start_work", doc="Creator: start a paid order.")
DeliverOrderView = action_view("mark_delivered", doc="Creator: mark the order delivered / ready.")
CompleteOrderView = action_view("confirm_completed", doc="Customer: confirm the order is complete.")
CancelOrderView = action_view("cancel", CancelSerializer, "Either side, before work starts. A paid order is refunded.")
ReportProblemView = action_view("report_problem", ProblemSerializer, "Either side, once work has started.")


class TestPaymentView(APIView):
    """Test mode only: pay for an order choosing the outcome. No money moves."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(request=TestPaymentSerializer, responses=OrderSerializer)
    def post(self, request, pk):
        order = get_object_or_404(selectors.orders_for_customer(request.user), pk=pk)
        serializer = TestPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payments.pay_in_test_mode(order, request.user, succeed=serializer.validated_data["outcome"] == "success")
        return order_response(request, order)
