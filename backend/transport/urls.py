from django.urls import path

from .trip_routes import TripRouteListView, TripRouteSearchView, TripRouteSelectionView, TripRouteSummaryView
from .views import TransportSearchView

urlpatterns = [
    path("transport/search/", TransportSearchView.as_view(), name="transport-search"),
    path("trips/<int:tid>/route-search/", TripRouteSearchView.as_view(), name="trip-route-search"),
    path("trips/<int:tid>/route-segments/", TripRouteListView.as_view(), name="trip-route-list"),
    path("trips/<int:tid>/route-segments/selection/", TripRouteSelectionView.as_view(), name="trip-route-selection"),
    path("trips/<int:tid>/route-summary/", TripRouteSummaryView.as_view(), name="trip-route-summary"),
]
