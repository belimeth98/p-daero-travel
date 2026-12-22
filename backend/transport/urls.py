from django.urls import path

from .distance import TripSegmentDistanceView
from .trip_routes import TripRouteListView, TripRouteSearchView, TripRouteSelectionView, TripRouteSummaryView
from .views import TransportLocationSearchView, TransportSearchView, TransportStopSearchView

urlpatterns = [
    path("transport/stops/search/", TransportStopSearchView.as_view(), name="transport-stop-search"),
    path("transport/locations/search/", TransportLocationSearchView.as_view(), name="transport-location-search"),
    path("transport/search/", TransportSearchView.as_view(), name="transport-search"),
    path("trips/<int:tid>/segment-distance/", TripSegmentDistanceView.as_view(), name="trip-segment-distance"),
    path("trips/<int:tid>/route-search/", TripRouteSearchView.as_view(), name="trip-route-search"),
    path("trips/<int:tid>/route-segments/", TripRouteListView.as_view(), name="trip-route-list"),
    path("trips/<int:tid>/route-segments/selection/", TripRouteSelectionView.as_view(), name="trip-route-selection"),
    path("trips/<int:tid>/route-summary/", TripRouteSummaryView.as_view(), name="trip-route-summary"),
]
