from django.urls import path

from .views import TripDetailView, TripListView

urlpatterns = [
    path("trips/", TripListView.as_view(), name="trip-list"),
    path("trips/<int:tid>/", TripDetailView.as_view(), name="trip-detail"),
]
