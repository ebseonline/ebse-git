from django.urls import path

from . import views


urlpatterns = [
    # Public marketplace
    path("categories/", views.CategoryListView.as_view(), name="categories"),
    path("listings/", views.ListingListView.as_view(), name="listings"),
    path("listings/cities/", views.ListingCitiesView.as_view(), name="listing-cities"),
    path("listings/<slug:slug>/", views.ListingDetailView.as_view(), name="listing-detail"),
    # A creator's own listings
    path("creators/me/categories/", views.MyCategoriesView.as_view(), name="my-categories"),
    path("creators/me/listings/", views.MyListingsView.as_view(), name="my-listings"),
    path("creators/me/listings/<uuid:pk>/", views.MyListingDetailView.as_view(), name="my-listing"),
    path("creators/me/listings/<uuid:pk>/publish/", views.MyListingPublishView.as_view(), name="my-listing-publish"),
    path("creators/me/listings/<uuid:pk>/pause/", views.MyListingPauseView.as_view(), name="my-listing-pause"),
    path("creators/me/listings/<uuid:pk>/images/", views.MyListingImagesView.as_view(), name="my-listing-images"),
    path(
        "creators/me/listings/<uuid:pk>/images/reorder/",
        views.MyListingImageOrderView.as_view(),
        name="my-listing-image-order",
    ),
    path(
        "creators/me/listings/<uuid:pk>/images/<uuid:image_id>/",
        views.MyListingImageDetailView.as_view(),
        name="my-listing-image",
    ),
]
