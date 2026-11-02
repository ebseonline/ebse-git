from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.template.response import TemplateResponse
from django.utils.html import format_html

from apps.core.exceptions import DomainError

from . import services
from .models import CreatorProfile, PortfolioItem


class ReviewNoteForm(forms.Form):
    note = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4, "cols": 60}),
        help_text="Shown to the creator.",
    )


class PortfolioInline(admin.TabularInline):
    model = PortfolioItem
    extra = 0
    fields = ("preview", "caption", "sort_order")
    readonly_fields = ("preview",)

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Photo")
    def preview(self, obj):
        return format_html('<img src="{}" alt="" style="height:80px;border-radius:4px">', obj.thumbnail.url)


@admin.register(CreatorProfile)
class CreatorProfileAdmin(admin.ModelAdmin):
    inlines = (PortfolioInline,)
    list_display = (
        "display_name",
        "user",
        "city",
        "approval_status",
        "submitted_at",
        "is_accepting_orders",
        "created_at",
    )
    list_filter = ("approval_status", "is_accepting_orders", "city")
    list_select_related = ("user",)
    search_fields = ("display_name", "slug", "user__username", "user__email", "city", "area", "pincode")
    ordering = ("submitted_at", "created_at")  # oldest submissions first = review queue order
    actions = ("approve_profiles", "reject_profiles", "suspend_profiles", "reinstate_profiles")
    readonly_fields = (
        "user",
        "slug",
        "approval_status",
        "submitted_at",
        "reviewed_at",
        "reviewed_by",
        "review_note",
        "created_at",
        "updated_at",
    )
    fieldsets = (
        (None, {"fields": ("user", "display_name", "slug", "bio", "photo")}),
        ("Location", {"fields": ("area", "city", "pincode", "latitude", "longitude", "service_radius_km")}),
        (
            "Fulfilment & availability",
            {
                "fields": (
                    "offers_pickup",
                    "offers_creator_delivery",
                    "offers_creator_travel",
                    "offers_courier",
                    "is_accepting_orders",
                )
            },
        ),
        (
            "Approval (change with the list actions)",
            {"fields": ("approval_status", "submitted_at", "reviewed_at", "reviewed_by", "review_note")},
        ),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )

    def has_add_permission(self, request):
        # Profiles are created by users through "Become a Creator".
        return False

    @admin.action(description="Approve selected profiles (Verified Creator)")
    def approve_profiles(self, request, queryset):
        self._apply(request, queryset, lambda p: services.approve(p, request.user), "approved")

    @admin.action(description="Reinstate selected suspended profiles")
    def reinstate_profiles(self, request, queryset):
        self._apply(request, queryset, lambda p: services.reinstate(p, request.user), "reinstated")

    @admin.action(description="Reject selected profiles…")
    def reject_profiles(self, request, queryset):
        return self._with_note(request, queryset, services.reject, "reject_profiles", "Reject", "rejected")

    @admin.action(description="Suspend selected profiles…")
    def suspend_profiles(self, request, queryset):
        return self._with_note(request, queryset, services.suspend, "suspend_profiles", "Suspend", "suspended")

    def _with_note(self, request, queryset, service, action_name, verb, past_tense):
        """Intermediate page asking for the note shown to the creator."""
        form = ReviewNoteForm(request.POST if "apply" in request.POST else None)
        if form.is_bound and form.is_valid():
            note = form.cleaned_data["note"]
            self._apply(request, queryset, lambda p: service(p, request.user, note), past_tense)
            return None
        return TemplateResponse(
            request,
            "admin/creators/review_note.html",
            {
                **self.admin_site.each_context(request),
                "title": f"{verb} creator profiles",
                "verb": verb,
                "form": form,
                "queryset": queryset,
                "action_name": action_name,
                "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME,
                "opts": self.model._meta,
            },
        )

    def _apply(self, request, queryset, operation, past_tense):
        done, failed = 0, []
        for profile in queryset:
            try:
                operation(profile)
                done += 1
            except DomainError as exc:
                failed.append(f"{profile.display_name}: {exc.message}")
        if done:
            self.message_user(request, f"{done} profile(s) {past_tense}.", messages.SUCCESS)
        for failure in failed:
            self.message_user(request, failure, messages.WARNING)
