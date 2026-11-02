from django.contrib import admin

from .models import Requirement


@admin.register(Requirement)
class RequirementAdmin(admin.ModelAdmin):
    list_display = ("title", "customer", "category", "city", "is_direct_request", "status", "expires_at", "created_at")
    list_filter = ("status", "is_remote_ok", "category")
    list_select_related = ("customer", "category")
    search_fields = ("title", "description", "customer__email", "customer__username", "city")
    date_hierarchy = "created_at"
    readonly_fields = ("customer", "target_listing", "target_creator", "created_at", "updated_at", "closed_at")

    def has_add_permission(self, request):
        return False

    @admin.display(boolean=True, description="Direct")
    def is_direct_request(self, obj):
        return obj.is_direct
