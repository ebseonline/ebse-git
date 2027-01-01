from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.template.response import TemplateResponse
from django.utils.html import format_html

from apps.core.exceptions import DomainError

from . import services
from .models import Category, Listing, ListingImage, ProductDetails, ServiceDetails


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "kind", "is_featured", "is_active", "sort_order", "created_by", "created_at")
    list_select_related = ("parent", "created_by")
    readonly_fields = ("created_by",)
    list_editable = ("is_featured", "is_active", "sort_order")
    list_filter = (
        ("created_by", admin.EmptyFieldListFilter),
        "kind",
        "is_active",
        "is_featured",
        ("parent", admin.RelatedOnlyFieldListFilter),
    )
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("parent__sort_order", "parent__name", "sort_order", "name")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "parent":
            kwargs["queryset"] = Category.objects.filter(parent__isnull=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class RemovalNoteForm(forms.Form):
    note = forms.CharField(
        label="Reason",
        widget=forms.Textarea(attrs={"rows": 4, "cols": 60}),
        help_text="Shown to the creator.",
    )


class ProductDetailsInline(admin.StackedInline):
    model = ProductDetails
    can_delete = False
    extra = 0


class ServiceDetailsInline(admin.StackedInline):
    model = ServiceDetails
    can_delete = False
    extra = 0


class ListingImageInline(admin.TabularInline):
    model = ListingImage
    extra = 0
    fields = ("preview", "sort_order")
    readonly_fields = ("preview",)
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Photo")
    def preview(self, obj):
        return format_html('<img src="{}" alt="" style="height:80px;border-radius:4px">', obj.thumbnail.url)


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ("title", "creator", "listing_type", "category", "price", "status", "is_featured", "published_at")
    list_editable = ("is_featured",)
    list_filter = ("status", "listing_type", "is_featured", "category")
    list_select_related = ("creator", "category__parent")
    search_fields = ("title", "slug", "creator__display_name", "creator__user__email")
    date_hierarchy = "created_at"
    actions = ("remove_listings", "restore_listings")
    readonly_fields = (
        "creator",
        "listing_type",
        "slug",
        "status",
        "published_at",
        "moderation_note",
        "moderated_at",
        "moderated_by",
        "created_at",
        "updated_at",
    )
    fieldsets = (
        (None, {"fields": ("creator", "listing_type", "title", "slug", "category", "description", "price")}),
        (
            "Fulfilment",
            {
                "fields": (
                    "offers_pickup",
                    "offers_creator_delivery",
                    "offers_creator_travel",
                    "offers_courier",
                    "offers_online",
                )
            },
        ),
        ("Visibility", {"fields": ("status", "published_at", "is_featured")}),
        ("Moderation (use the list actions)", {"fields": ("moderation_note", "moderated_at", "moderated_by")}),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )

    def has_add_permission(self, request):
        # Listings are created by approved creators through the app.
        return False

    def get_inlines(self, request, obj):
        if obj is None:
            return []
        details = ProductDetailsInline if obj.is_product else ServiceDetailsInline
        return [details, ListingImageInline]

    @admin.action(description="Remove selected listings (with a reason)…")
    def remove_listings(self, request, queryset):
        form = RemovalNoteForm(request.POST if "apply" in request.POST else None)
        if form.is_bound and form.is_valid():
            note = form.cleaned_data["note"]
            self._apply(request, queryset, lambda listing: services.remove(listing, request.user, note), "removed")
            return None
        return TemplateResponse(
            request,
            "admin/catalog/removal_note.html",
            {
                **self.admin_site.each_context(request),
                "title": "Remove listings",
                "form": form,
                "queryset": queryset,
                "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME,
                "opts": self.model._meta,
            },
        )

    @admin.action(description="Restore selected removed listings (unpublished)")
    def restore_listings(self, request, queryset):
        self._apply(request, queryset, lambda listing: services.restore(listing, request.user), "restored")

    def _apply(self, request, queryset, operation, past_tense):
        done, failed = 0, []
        for listing in queryset:
            try:
                operation(listing)
                done += 1
            except DomainError as exc:
                failed.append(f"{listing.title}: {exc.message}")
        if done:
            self.message_user(request, f"{done} listing(s) {past_tense}.", messages.SUCCESS)
        for failure in failed:
            self.message_user(request, failure, messages.WARNING)
