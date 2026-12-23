from django.urls import path

from .views import (
    AvatarView,
    CsrfCookieView,
    DeactivationView,
    LoginView,
    LogoutView,
    MyAccountView,
    NicknameCheckView,
    PasswordChangeView,
    SignupView,
    TravelProfileView,
    UsernameCheckView,
)

app_name = "accounts"

urlpatterns = [
    path("auth/csrf/", CsrfCookieView.as_view(), name="csrf"),
    path("auth/signup/", SignupView.as_view(), name="signup"),
    path("auth/username-check/", UsernameCheckView.as_view(), name="username-check"),
    path("auth/nickname-check/", NicknameCheckView.as_view(), name="nickname-check"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("accounts/me/", MyAccountView.as_view(), name="me"),
    path("accounts/me/avatar/", AvatarView.as_view(), name="avatar"),
    path("accounts/me/travel-profile/", TravelProfileView.as_view(), name="travel-profile"),
    path("accounts/me/password/", PasswordChangeView.as_view(), name="password"),
    path("accounts/me/deactivation/", DeactivationView.as_view(), name="deactivation"),
]
