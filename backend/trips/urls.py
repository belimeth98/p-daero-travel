from django.urls import path

from .flights import FlightCollectionView, FlightDetailView
from .itineraries import ItineraryCollectionView, ItineraryDetailView, ItineraryValidationView
from .views import TripCityCollectionView, TripCityDetailView, TripDetailView, TripListView

from .external_places import ExternalPlaceItineraryView, ItineraryExternalPlaceView, PlaceLookupView

from .map_places import ItineraryMapPlaceView

urlpatterns = [
    path("trips/<int:tid>/itineraries/<int:pk>/map-place/", ItineraryMapPlaceView.as_view(), name="itinerary-map-place"),
    path("trips/<int:tid>/place-lookup/", PlaceLookupView.as_view(), name="place-lookup"),
    path("trips/<int:tid>/external-place-itineraries/", ExternalPlaceItineraryView.as_view(), name="external-place-itinerary"),
    path("trips/<int:tid>/itineraries/<int:pk>/external-place/", ItineraryExternalPlaceView.as_view(), name="itinerary-external-place"),
    path("trips/", TripListView.as_view(), name="trip-list"),
    path("trips/<int:tid>/", TripDetailView.as_view(), name="trip-detail"),
    path("trips/<int:tid>/cities/", TripCityCollectionView.as_view(), name="trip-city-list"),
    path("trips/<int:tid>/cities/<int:pk>/", TripCityDetailView.as_view(), name="trip-city-detail"),
    path("trips/<int:tid>/itineraries/", ItineraryCollectionView.as_view(), name="itinerary-list"),
    path("trips/<int:tid>/itineraries/<int:pk>/", ItineraryDetailView.as_view(), name="itinerary-detail"),
    path("trips/<int:tid>/itinerary-validation/", ItineraryValidationView.as_view(), name="itinerary-validation"),
    path("trips/<int:tid>/flights/", FlightCollectionView.as_view(), name="trip-flight-list"),
    path("trips/<int:tid>/flights/<int:pk>/", FlightDetailView.as_view(), name="trip-flight-detail"),
]
