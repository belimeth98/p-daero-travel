from django.conf import settings
from django.contrib.auth import SESSION_KEY, get_user_model
from django.contrib.sessions.models import Session
from django.test import TestCase, override_settings
from django.urls import path, reverse
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView

from config.urls import urlpatterns as project_urls

User = get_user_model()


class SessionProbeView(APIView):
    def post(self, request):
        return Response({"user_id": request.user.pk})


urlpatterns = [
    *project_urls,
    path("api/v1/test/session/", SessionProbeView.as_view(), name="test-session"),
]


@override_settings(ROOT_URLCONF=__name__)
class LoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = "  Trail!Frost_7429  "
        cls.user = User.objects.create_user(
            username="trail-traveler",
            password=cls.password,
            nickname="산길 여행자",
            email="trail@example.com",
        )
        cls.inactive = User.objects.create_user(
            username="inactive-traveler",
            password=cls.password,
            nickname="비활성 여행자",
            is_active=False,
        )

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.url = reverse("accounts:login")
        self.credentials = {"username": self.user.username, "password": self.password}

    def csrf_token(self):
        response = self.client.get(reverse("accounts:csrf"))
        self.assertEqual(response.status_code, 200)
        return response.cookies[settings.CSRF_COOKIE_NAME].value

    def post_login(self, payload, token, *, origin="http://testserver"):
        return self.client.post(
            self.url,
            payload,
            format="json",
            HTTP_ORIGIN=origin,
            HTTP_X_CSRFTOKEN=token,
        )

    def test_login_returns_safe_user_fields_and_sets_session_cookie(self):
        response = self.post_login(self.credentials, self.csrf_token())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"id": self.user.pk, "username": self.user.username, "nickname": self.user.nickname},
        )
        self.assertIn("no-store", response["Cache-Control"])
        self.assertTrue(response.cookies[settings.SESSION_COOKIE_NAME]["httponly"])
        self.assertEqual(self.client.session[SESSION_KEY], str(self.user.pk))

    def test_login_rotates_session_key_and_csrf_token(self):
        anonymous_session = self.client.session
        anonymous_session["anonymous_value"] = "kept"
        anonymous_session.save()
        old_session_key = anonymous_session.session_key
        old_csrf_token = self.csrf_token()

        response = self.post_login(self.credentials, old_csrf_token)
        self.assertEqual(response.status_code, 200)
        new_session_key = response.cookies[settings.SESSION_COOKIE_NAME].value
        new_csrf_token = response.cookies[settings.CSRF_COOKIE_NAME].value
        self.assertNotEqual(new_session_key, old_session_key)
        self.assertFalse(Session.objects.filter(session_key=old_session_key).exists())
        self.assertEqual(self.client.session["anonymous_value"], "kept")
        self.assertNotEqual(new_csrf_token, old_csrf_token)

        protected_url = reverse("test-session")
        stale = self.client.post(protected_url, {}, HTTP_X_CSRFTOKEN=old_csrf_token)
        self.assertEqual(stale.status_code, 403)
        latest = self.client.post(protected_url, {}, HTTP_X_CSRFTOKEN=new_csrf_token)
        self.assertEqual(latest.status_code, 200)
        self.assertEqual(latest.json(), {"user_id": self.user.pk})

    def test_login_normalizes_username_like_signup(self):
        response = self.post_login(
            {**self.credentials, "username": "  ｔrail-traveler  "},
            self.csrf_token(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], self.user.username)

    def test_login_accepts_existing_password_without_applying_signup_policy(self):
        self.user.set_password("short")
        self.user.save(update_fields=["password"])
        response = self.post_login(
            {**self.credentials, "password": "short"},
            self.csrf_token(),
        )
        self.assertEqual(response.status_code, 200)

    def test_invalid_credentials_and_inactive_accounts_return_same_error(self):
        token = self.csrf_token()
        attempts = [
            {**self.credentials, "password": self.password.strip()},
            {**self.credentials, "username": "unknown-traveler"},
            {**self.credentials, "username": self.inactive.username},
            {**self.credentials, "username": self.user.email},
        ]
        errors = []
        for payload in attempts:
            response = self.post_login(payload, token)
            self.assertEqual(response.status_code, 401)
            self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)
            errors.append(response.json()["error"])
        self.assertEqual(errors[0]["code"], "AUTHENTICATION_REQUIRED")
        self.assertEqual(errors, [errors[0]] * len(attempts))
        self.assertNotIn(settings.SESSION_COOKIE_NAME, self.client.cookies)

    def test_login_reports_missing_fields(self):
        response = self.post_login({}, self.csrf_token())
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(set(response.json()["error"]["fields"]), {"username", "password"})

    def test_login_rejects_missing_csrf_header(self):
        self.csrf_token()
        response = self.client.post(self.url, self.credentials, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        self.assertNotIn(settings.SESSION_COOKIE_NAME, self.client.cookies)

    def test_login_rejects_foreign_origin_with_valid_token(self):
        response = self.post_login(
            self.credentials, self.csrf_token(), origin="https://foreign.example"
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        self.assertNotIn(settings.SESSION_COOKIE_NAME, self.client.cookies)

    def test_login_rejects_existing_authenticated_session(self):
        self.client.force_login(self.user)
        old_session_key = self.client.session.session_key
        response = self.post_login(self.credentials, self.csrf_token())
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "ALREADY_AUTHENTICATED")
        self.assertEqual(self.client.session.session_key, old_session_key)
        self.assertEqual(self.client.session[SESSION_KEY], str(self.user.pk))
