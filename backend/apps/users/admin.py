from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import UserCreationForm

from . import services
from .models import User


class AdminUserCreationForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    add_form = AdminUserCreationForm
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "email", "password1", "password2")}),
    )
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "email", "phone")}),
        ("Verification", {"fields": ("is_email_verified", "is_phone_verified")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    list_display = (
        "email",
        "username",
        "first_name",
        "last_name",
        "is_email_verified",
        "creator_status",
        "is_active",
        "date_joined",
    )
    list_filter = ("is_email_verified", "is_active", "is_staff", "creator_profile__approval_status")
    list_select_related = ("creator_profile",)
    search_fields = ("email", "username", "first_name", "last_name", "phone")
    ordering = ("-date_joined",)
    actions = ("mark_email_verified",)

    @admin.display(description="Creator")
    def creator_status(self, obj):
        profile = getattr(obj, "creator_profile", None)
        return profile.get_approval_status_display() if profile else "—"

    @admin.action(description="Mark email as verified")
    def mark_email_verified(self, request, queryset):
        updated = queryset.filter(is_email_verified=False).update(is_email_verified=True)
        self.message_user(request, f"{updated} user(s) marked as verified.", messages.SUCCESS)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and "is_active" in form.changed_data and not obj.is_active:
            # Deactivated accounts lose every session immediately.
            services.revoke_all_refresh_tokens(obj)
