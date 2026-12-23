from django.urls import path

from . import views, search, photo

app_name = "destinations"
urlpatterns = [
    path("destinations/", search.DestinationList.as_view(), name="destination-list"),
    path("destinations/recommendations/", search.DestinationRecommendations.as_view(), name="recommendations"),
    path("destinations/<int:pk>/", search.DestinationDetail.as_view(), name="destination-detail"),
    path("destinations/<int:pk>/nearby/", search.DestinationNearby.as_view(), name="destination-nearby"),
    path("destinations/<int:pk>/photo/", photo.DestinationPhoto.as_view(), name="destination-photo"),
    path("destinations/<int:pk>/favorite/", search.FavoriteToggle.as_view(), name="favorite-toggle"),
    path("accounts/me/favorites/", search.FavoriteList.as_view(), name="favorite-list"),
    path("countries/", views.CountryList.as_view(), name="country-list"),
    path("countries/<str:code>/cities/", views.CountryCityList.as_view(), name="country-city-list"),
    path("currencies/", views.CurrencyList.as_view(), name="currency-list"),
    path("cities/<int:pk>/service-support/", views.CityServiceSupportList.as_view(), name="city-service-support"),
]
