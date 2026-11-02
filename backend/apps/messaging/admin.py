from django.contrib import admin

from .models import Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    can_delete = False
    fields = ("created_at", "sender", "kind", "body", "contains_contact_info")
    readonly_fields = fields
    ordering = ("created_at",)

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    """Read-only. Staff see the original text, including any hidden contact details."""

    list_display = ("customer", "creator", "last_message_at", "created_at")
    search_fields = ("customer__email", "customer__username", "creator__display_name")
    list_select_related = ("customer", "creator")
    readonly_fields = ("customer", "creator", "last_message_at", "customer_read_at", "creator_read_at", "created_at")
    inlines = (MessageInline,)

    def has_add_permission(self, request):
        return False


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    """Moderation view: filter by "contains contact info" to review attempts to move off EBSE."""

    list_display = ("created_at", "sender", "conversation", "kind", "contains_contact_info", "short_body")
    list_filter = ("contains_contact_info", "kind")
    search_fields = ("body", "sender__email")
    list_select_related = ("sender", "conversation__customer", "conversation__creator")
    readonly_fields = ("conversation", "sender", "kind", "body", "visible_body", "contains_contact_info",
                       "listing", "requirement", "quotation", "created_at")

    def has_add_permission(self, request):
        return False

    @admin.display(description="Message")
    def short_body(self, obj):
        return obj.body[:80]
