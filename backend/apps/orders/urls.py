from django.urls import path

from . import views

urlpatterns = [
    path("cart/", views.CartView.as_view(), name="cart"),
    path("cart/items/", views.CartItemsView.as_view(), name="cart-items"),
    path("cart/items/<uuid:pk>/", views.CartItemView.as_view(), name="cart-item"),
    path("checkout/", views.CheckoutView.as_view(), name="checkout"),
    path("orders/", views.OrderListView.as_view(), name="orders"),
    path("orders/received/", views.ReceivedOrdersView.as_view(), name="orders-received"),
    path("orders/<uuid:pk>/", views.OrderDetailView.as_view(), name="order-detail"),
    path("orders/<uuid:pk>/pay/", views.TestPaymentView.as_view(), name="order-pay"),
    path("orders/<uuid:pk>/start/", views.StartOrderView.as_view(), name="order-start"),
    path("orders/<uuid:pk>/deliver/", views.DeliverOrderView.as_view(), name="order-deliver"),
    path("orders/<uuid:pk>/complete/", views.CompleteOrderView.as_view(), name="order-complete"),
    path("orders/<uuid:pk>/cancel/", views.CancelOrderView.as_view(), name="order-cancel"),
    path("orders/<uuid:pk>/report-problem/", views.ReportProblemView.as_view(), name="order-report-problem"),
]
