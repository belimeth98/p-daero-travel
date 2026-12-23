from django.conf import settings
from django.contrib import admin
from django.http import FileResponse
from django.urls import include, path, re_path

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



def spa_index(request):
    response = FileResponse((settings.FRONTEND_DIST / "index.html").open("rb"))
    response["Cache-Control"] = "no-cache"
    return response


if settings.FRONTEND_DIST:
    # Vue router history mode: every non-API path loads the SPA.
    urlpatterns.append(re_path(r"^(?!api/|admin|static/).*$", spa_index))

handler404 = "common.exceptions.not_found"
handler500 = "common.exceptions.server_error"
