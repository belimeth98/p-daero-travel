from django.urls import path

from .proposal_views import (
    ProposalApprovalView, ProposalCancellationView, ProposalCollectionView, ProposalDetailView, ReplanHistoryView,
)
from .views import ChatMessageView, ChatSessionDetailView, ChatSessionListView

urlpatterns = [
    path("ai/sessions/", ChatSessionListView.as_view(), name="ai-session-list"),
    path("ai/sessions/<int:pk>/", ChatSessionDetailView.as_view(), name="ai-session-detail"),
    path("ai/sessions/<int:pk>/messages/", ChatMessageView.as_view(), name="ai-session-messages"),
    path("trips/<int:tid>/ai-proposals/", ProposalCollectionView.as_view(), name="ai-proposal-list"),
    path("trips/<int:tid>/ai-proposals/<int:pid>/", ProposalDetailView.as_view(), name="ai-proposal-detail"),
    path("trips/<int:tid>/ai-proposals/<int:pid>/approval/", ProposalApprovalView.as_view(),
         name="ai-proposal-approval"),
    path("trips/<int:tid>/ai-proposals/<int:pid>/cancellation/", ProposalCancellationView.as_view(),
         name="ai-proposal-cancellation"),
    path("trips/<int:tid>/replan-history/", ReplanHistoryView.as_view(), name="replan-history"),
]
