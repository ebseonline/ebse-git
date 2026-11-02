from django.urls import path

from . import views


urlpatterns = [
    path("quotations/sent/", views.SentQuotationsView.as_view(), name="quotations-sent"),
    path("quotations/<uuid:pk>/accept/", views.AcceptQuotationView.as_view(), name="quotation-accept"),
    path("quotations/<uuid:pk>/decline/", views.DeclineQuotationView.as_view(), name="quotation-decline"),
    path("quotations/<uuid:pk>/withdraw/", views.WithdrawQuotationView.as_view(), name="quotation-withdraw"),
]
