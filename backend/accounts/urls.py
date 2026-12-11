from django.urls import path

from .views import CsrfCookieView

app_name = "accounts"

urlpatterns = [
    path("csrf/", CsrfCookieView.as_view(), name="csrf"),
]
