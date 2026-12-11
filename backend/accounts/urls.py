from django.urls import path

from .views import CsrfCookieView, SignupView

app_name = "accounts"

urlpatterns = [
    path("csrf/", CsrfCookieView.as_view(), name="csrf"),
    path("signup/", SignupView.as_view(), name="signup"),
]
