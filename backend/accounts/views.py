from contextlib import suppress
from functools import partial
from uuid import uuid4

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.hashers import check_password
from django.db import transaction
from django.http import FileResponse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, NotFound, ValidationError
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from common.exceptions import error_payload

from .models import TravelProfile, User
from .serializers import (
    AvatarUploadSerializer,
    DeactivationSerializer,
    LoginSerializer,
    MyAccountSerializer,
    NicknameCheckSerializer,
    PasswordChangeSerializer,
    SignupSerializer,
    TravelProfileSerializer,
    UsernameCheckSerializer,
    ensure_nickname_free,
)


def already_authenticated_response():
    return Response(
        error_payload(
            status.HTTP_409_CONFLICT,
            error=("ALREADY_AUTHENTICATED", "이미 로그인되어 있어요."),
        ),
        status=status.HTTP_409_CONFLICT,
    )


@method_decorator([ensure_csrf_cookie, never_cache], name="dispatch")
class CsrfCookieView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response()


@method_decorator([never_cache, sensitive_post_parameters("password"), csrf_protect], name="dispatch")
class SignupView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if request.user.is_authenticated:
            return already_authenticated_response()

        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        login(request._request, user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class NicknameCheckThrottle(AnonRateThrottle):
    scope = "nickname-check"
    rate = "30/min"


@method_decorator(never_cache, name="dispatch")
class NicknameCheckView(APIView):
    """Lets the signup and account forms ask before submitting. Saving checks again."""

    permission_classes = [AllowAny]
    throttle_classes = [NicknameCheckThrottle]

    def get(self, request):
        serializer = NicknameCheckSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            # A signed-in member may change only the letter case of their own nickname.
            user = request.user if request.user.is_authenticated else None
            ensure_nickname_free(serializer.validated_data["nickname"], user)
        except ValidationError:
            return Response({"available": False})
        return Response({"available": True})


class UsernameCheckThrottle(AnonRateThrottle):
    scope = "username-check"
    rate = "30/min"


@method_decorator(never_cache, name="dispatch")
class UsernameCheckView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [UsernameCheckThrottle]

    def get(self, request):
        serializer = UsernameCheckSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response({"available": serializer.available})


@method_decorator([never_cache, sensitive_post_parameters("password"), csrf_protect], name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]

    @sensitive_variables("serializer")
    def post(self, request):
        if request.user.is_authenticated:
            return already_authenticated_response()

        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        django_request = request._request
        user = authenticate(django_request, **serializer.validated_data)
        if user is None or not user.is_active:
            raise AuthenticationFailed()

        login(django_request, user)
        return Response({"id": user.pk, "username": user.username, "nickname": user.nickname})


@method_decorator(never_cache, name="dispatch")
class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(never_cache, name="dispatch")
class MyAccountView(RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = MyAccountSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        user = self.request.user
        self.check_object_permissions(self.request, user)
        return user


@method_decorator(never_cache, name="dispatch")
class TravelProfileView(RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TravelProfileSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        user = self.request.user
        profile = TravelProfile.objects.filter(user=user).first()
        if profile is None:
            profile = TravelProfile(user=user)
        self.check_object_permissions(self.request, profile)
        return profile


@method_decorator([never_cache, sensitive_post_parameters("password")], name="dispatch")
class DeactivationView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    @sensitive_variables("serializer", "password_hash")
    def post(self, request):
        serializer = DeactivationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        password_hash = user.password
        if not check_password(serializer.validated_data["password"], password_hash):
            raise ValidationError({"password": ["현재 비밀번호를 확인해 주세요."]})

        with transaction.atomic():
            changed = User.objects.filter(pk=user.pk, is_active=True, password=password_hash).update(
                is_active=False,
            )
            if not changed:
                return Response(error_payload(status.HTTP_409_CONFLICT), status=status.HTTP_409_CONFLICT)
            user.is_active = False
            logout(request._request)

        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator([never_cache, sensitive_post_parameters("current_password", "new_password")], name="dispatch")
class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    @sensitive_variables("serializer", "password_hash")
    def post(self, request):
        user = request.user
        serializer = PasswordChangeSerializer(data=request.data, context={"user": user})
        serializer.is_valid(raise_exception=True)
        password_hash = user.password
        if not check_password(serializer.validated_data["current_password"], password_hash):
            raise ValidationError({"current_password": ["현재 비밀번호를 확인해 주세요."]})

        with transaction.atomic():
            user.set_password(serializer.validated_data["new_password"])
            changed = User.objects.filter(pk=user.pk, is_active=True, password=password_hash).update(
                password=user.password,
            )
            if not changed:
                return Response(error_payload(status.HTTP_409_CONFLICT), status=status.HTTP_409_CONFLICT)
        # The password hash is part of the session; other devices are signed out, this one stays signed in.
        update_session_auth_hash(request._request, user)
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(never_cache, name="dispatch")
class AvatarView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def perform_content_negotiation(self, request, force=False):
        if request.method in {"GET", "HEAD"}:
            # FileResponse writes the PNG directly. API errors still use JSON.
            renderer = self.get_renderers()[0]
            return renderer, renderer.media_type
        return super().perform_content_negotiation(request, force)

    def get(self, request):
        avatar = request.user.avatar
        if not avatar:
            raise NotFound()
        try:
            file = avatar.open("rb")
        except FileNotFoundError:
            raise NotFound() from None
        return FileResponse(file, content_type="image/png")

    def delete(self, request):
        user = request.user
        previous_name = user.avatar.name
        if previous_name:
            with transaction.atomic():
                updated = User.objects.filter(
                    pk=user.pk, is_active=True, avatar=previous_name,
                ).update(avatar="")
                if updated:
                    transaction.on_commit(partial(user.avatar.storage.delete, previous_name), robust=True)
            if not updated:
                return Response(error_payload(status.HTTP_409_CONFLICT), status=status.HTTP_409_CONFLICT)
            user.avatar = ""

        return Response(MyAccountSerializer(user).data)

    def put(self, request):
        serializer = AvatarUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        avatar = user.avatar
        previous_name = avatar.name
        avatar.save(f"{uuid4().hex}.png", serializer.validated_data["avatar"], save=False)

        try:
            with transaction.atomic():
                updated = User.objects.filter(
                    pk=user.pk, is_active=True, avatar=previous_name,
                ).update(avatar=avatar.name)
                if updated and previous_name:
                    transaction.on_commit(partial(avatar.storage.delete, previous_name), robust=True)
        except Exception:
            with suppress(OSError):
                avatar.storage.delete(avatar.name)
            raise

        if not updated:
            avatar.storage.delete(avatar.name)
            return Response(error_payload(status.HTTP_409_CONFLICT), status=status.HTTP_409_CONFLICT)

        return Response(MyAccountSerializer(user).data)
