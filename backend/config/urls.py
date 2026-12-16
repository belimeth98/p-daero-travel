from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("accounts.urls")),
    path("api/v1/", include("destinations.urls")),
    path("api/v1/", include("trips.urls")),
    path("api/v1/", include("records.urls")),
    path("api/v1/", include("transport.urls")),
    path("api/v1/", include("community.urls")),
    path("api/v1/", include("assistant.urls")),
]

handler404 = "common.exceptions.not_found"
handler500 = "common.exceptions.server_error"
