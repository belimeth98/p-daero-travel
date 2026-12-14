from django.urls import path

from .trip_routes import TripRouteSearchView, TripRouteSelectionView
from .views import TransportSearchView

urlpatterns = [
    path("transport/search/", TransportSearchView.as_view(), name="transport-search"),
    path("trips/<int:tid>/route-search/", TripRouteSearchView.as_view(), name="trip-route-search"),
    path("trips/<int:tid>/route-segments/selection/", TripRouteSelectionView.as_view(), name="trip-route-selection"),
]
