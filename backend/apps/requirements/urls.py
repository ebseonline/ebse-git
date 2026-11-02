from django.urls import path

from . import views


urlpatterns = [
    path("requirements/", views.MyRequirementsView.as_view(), name="requirements"),
    path("requirements/for-me/", views.CreatorFeedView.as_view(), name="requirements-feed"),
    path("requirements/<uuid:pk>/", views.RequirementDetailView.as_view(), name="requirement"),
    path("requirements/<uuid:pk>/close/", views.CloseRequirementView.as_view(), name="requirement-close"),
    path("requirements/<uuid:pk>/quotations/", views.SendQuotationView.as_view(), name="requirement-quote"),
]
