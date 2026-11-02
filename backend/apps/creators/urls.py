from django.urls import path

from . import views


urlpatterns = [
    path("creators/", views.PublicCreatorListView.as_view(), name="creators-list"),
    path("creators/me/", views.MyCreatorProfileView.as_view(), name="creators-me"),
    path("creators/me/submit/", views.SubmitCreatorProfileView.as_view(), name="creators-me-submit"),
    path("creators/me/photo/", views.MyPhotoView.as_view(), name="creators-me-photo"),
    path("creators/me/portfolio/", views.MyPortfolioView.as_view(), name="creators-me-portfolio"),
    path(
        "creators/me/portfolio/<uuid:pk>/",
        views.MyPortfolioItemView.as_view(),
        name="creators-me-portfolio-item",
    ),
    path("creators/<slug:slug>/", views.PublicCreatorProfileView.as_view(), name="creators-public"),
]
