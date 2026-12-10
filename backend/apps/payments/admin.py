from django.contrib import admin

from .models import Payment, PlatformFee


@admin.register(PlatformFee)
class PlatformFeeAdmin(admin.ModelAdmin):
    """To change the fee, add a new one: the newest applies to new orders. Old rows are history."""

    list_display = ("amount", "note", "created_at")
    fields = ("amount", "note")

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("order", "provider", "amount", "status", "created_at")
    list_filter = ("status", "provider")
    search_fields = ("order__number", "provider_reference")
    readonly_fields = [field.name for field in Payment._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
