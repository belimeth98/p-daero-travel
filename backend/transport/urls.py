from django.urls import path

from .places import TripSegmentPlacesView
from .trip_routes import TripRouteListView, TripRouteSelectionView, TripRouteSummaryView

urlpatterns = [
    path("trips/<int:tid>/segment-places/", TripSegmentPlacesView.as_view(), name="trip-segment-places"),
    path("trips/<int:tid>/route-segments/", TripRouteListView.as_view(), name="trip-route-list"),
    path("trips/<int:tid>/route-segments/selection/", TripRouteSelectionView.as_view(), name="trip-route-selection"),
    path("trips/<int:tid>/route-summary/", TripRouteSummaryView.as_view(), name="trip-route-summary"),
]
