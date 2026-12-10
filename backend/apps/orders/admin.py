from django.contrib import admin, messages

from apps.core.exceptions import DomainError
from apps.payments.models import Payment

from . import services
from .models import Order, OrderLine, OrderStatusEvent


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class OrderLineInline(ReadOnlyInline):
    model = OrderLine
    fields = ("kind", "description", "unit_price", "quantity", "unit_label", "amount")
    readonly_fields = fields


class OrderEventInline(ReadOnlyInline):
    model = OrderStatusEvent
    fields = ("created_at", "from_status", "to_status", "actor", "note")
    readonly_fields = fields


class PaymentInline(ReadOnlyInline):
    model = Payment
    fields = ("created_at", "provider", "provider_reference", "amount", "status", "failure_reason", "refunded_at")
    readonly_fields = fields


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """Orders are changed only through their lifecycle. Staff resolve reported problems with the
    two actions; everything else is read-only."""

    list_display = ("number", "customer", "creator", "status", "total", "platform_fee", "created_at")
    list_filter = ("status", "fulfilment")
    list_select_related = ("customer", "creator")
    search_fields = ("number", "customer__email", "customer__username", "creator__display_name")
    date_hierarchy = "created_at"
    inlines = (OrderLineInline, PaymentInline, OrderEventInline)
    actions = ("resolve_completed", "resolve_cancel_and_refund")
    readonly_fields = [field.name for field in Order._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def _resolve(self, request, queryset, action, done):
        changed = 0
        for order in queryset:
            try:
                action(order, request.user)
                changed += 1
            except DomainError as error:
                self.message_user(request, f"{order.number}: {error.message}", messages.WARNING)
        if changed:
            self.message_user(request, f"{changed} order(s) {done}.", messages.SUCCESS)

    @admin.action(description="Resolve problem: mark completed")
    def resolve_completed(self, request, queryset):
        self._resolve(request, queryset, services.resolve_completed, "marked completed")

    @admin.action(description="Resolve problem: cancel and refund")
    def resolve_cancel_and_refund(self, request, queryset):
        self._resolve(request, queryset, services.resolve_cancel_and_refund, "cancelled and refunded")
