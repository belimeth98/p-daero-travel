from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.hashers import check_password
from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.exceptions import error_payload

from .models import TravelProfile, User
from .serializers import (
    DeactivationSerializer,
    LoginSerializer,
    MyAccountSerializer,
    SignupSerializer,
    TravelProfileSerializer,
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


@method_decorator(csrf_protect, name="dispatch")
class SignupView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if request.user.is_authenticated:
            return already_authenticated_response()

        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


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
