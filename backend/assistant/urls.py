from django.urls import path

from .views import ChatSessionDetailView, ChatSessionListView

urlpatterns = [
    path("ai/sessions/", ChatSessionListView.as_view(), name="ai-session-list"),
    path("ai/sessions/<int:pk>/", ChatSessionDetailView.as_view(), name="ai-session-detail"),
]
