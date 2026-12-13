from django.urls import path

from .views import TripCityCollectionView, TripCityDetailView, TripDetailView, TripListView

urlpatterns = [
    path("trips/", TripListView.as_view(), name="trip-list"),
    path("trips/<int:tid>/", TripDetailView.as_view(), name="trip-detail"),
    path("trips/<int:tid>/cities/", TripCityCollectionView.as_view(), name="trip-city-list"),
    path("trips/<int:tid>/cities/<int:pk>/", TripCityDetailView.as_view(), name="trip-city-detail"),
]
