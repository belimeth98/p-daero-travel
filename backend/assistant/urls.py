from django.urls import path

from .proposal_views import (
    ProposalApprovalView, ProposalCancellationView, ProposalCollectionView, ProposalDetailView, ReplanHistoryView,
)
from .views import ChatMessageView, ChatSessionDetailView, ChatSessionListView
from .consult import ArrangeView, ConditionsView, ConsultMessageView, DraftView
from .guide import GuideView, GuidePlacesView, GuideRecommendationView, GuideProposalView
from .guide_places import GuidePlaceSearchView
from .place_preview import PlacePreviewView

urlpatterns = [
    path("trips/<int:tid>/guide/place-search/", GuidePlaceSearchView.as_view(), name="trip-guide-place-search"),
    path("trips/<int:tid>/guide/", GuideView.as_view(), name="trip-guide"),
    path("trips/<int:tid>/guide/places/", GuidePlacesView.as_view(), name="trip-guide-places"),
    path("trips/<int:tid>/guide/recommendations/", GuideRecommendationView.as_view(), name="trip-guide-recommendations"),
    path("trips/<int:tid>/guide/proposals/", GuideProposalView.as_view(), name="trip-guide-proposal"),
    path("ai/sessions/", ChatSessionListView.as_view(), name="ai-session-list"),
    path("ai/sessions/<int:pk>/", ChatSessionDetailView.as_view(), name="ai-session-detail"),
    path("ai/sessions/<int:pk>/messages/", ChatMessageView.as_view(), name="ai-session-messages"),
    path("ai/sessions/<int:pk>/consult/", ConsultMessageView.as_view(), name="ai-consult-message"),
    path("ai/sessions/<int:pk>/conditions/", ConditionsView.as_view(), name="ai-consult-conditions"),
    path("ai/sessions/<int:pk>/draft/", DraftView.as_view(), name="ai-consult-draft"),
    path("ai/sessions/<int:pk>/arrange/", ArrangeView.as_view(), name="ai-consult-arrange"),
    path("ai/sessions/<int:pk>/place-preview/", PlacePreviewView.as_view(), name="ai-consult-place-preview"),
    path("trips/<int:tid>/ai-proposals/", ProposalCollectionView.as_view(), name="ai-proposal-list"),
    path("trips/<int:tid>/ai-proposals/<int:pid>/", ProposalDetailView.as_view(), name="ai-proposal-detail"),
    path("trips/<int:tid>/ai-proposals/<int:pid>/approval/", ProposalApprovalView.as_view(),
         name="ai-proposal-approval"),
    path("trips/<int:tid>/ai-proposals/<int:pid>/cancellation/", ProposalCancellationView.as_view(),
         name="ai-proposal-cancellation"),
    path("trips/<int:tid>/replan-history/", ReplanHistoryView.as_view(), name="replan-history"),
]
