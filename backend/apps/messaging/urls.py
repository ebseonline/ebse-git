from django.urls import path

from . import views


urlpatterns = [
    path("conversations/", views.ConversationListView.as_view(), name="conversations"),
    path("conversations/unread/", views.UnreadView.as_view(), name="conversations-unread"),
    path("conversations/<uuid:pk>/", views.ConversationDetailView.as_view(), name="conversation"),
    path("conversations/<uuid:pk>/messages/", views.MessagesView.as_view(), name="conversation-messages"),
    path("conversations/<uuid:pk>/read/", views.MarkReadView.as_view(), name="conversation-read"),
]
