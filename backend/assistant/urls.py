from django.urls import path

from .views import ChatMessageView, ChatSessionDetailView, ChatSessionListView

urlpatterns = [
    path("ai/sessions/", ChatSessionListView.as_view(), name="ai-session-list"),
    path("ai/sessions/<int:pk>/", ChatSessionDetailView.as_view(), name="ai-session-detail"),
    path("ai/sessions/<int:pk>/messages/", ChatMessageView.as_view(), name="ai-session-messages"),
]
