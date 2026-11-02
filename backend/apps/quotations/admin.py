from django.contrib import admin

from .models import Quotation, QuotationLine


class QuotationLineInline(admin.TabularInline):
    model = QuotationLine
    extra = 0
    can_delete = False
    readonly_fields = ("kind", "description", "amount", "sort_order")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = ("requirement", "creator", "total", "status", "valid_until", "created_at")
    list_filter = ("status",)
    list_select_related = ("requirement", "creator")
    search_fields = ("requirement__title", "creator__display_name")
    inlines = (QuotationLineInline,)
    readonly_fields = ("requirement", "creator", "total", "valid_until", "status", "responded_at", "message", "created_at")

    def has_add_permission(self, request):
        return False
