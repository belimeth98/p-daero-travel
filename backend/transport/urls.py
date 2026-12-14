from django.urls import path

from .views import TransportSearchView

urlpatterns = [
    path("transport/search/", TransportSearchView.as_view(), name="transport-search"),
]
