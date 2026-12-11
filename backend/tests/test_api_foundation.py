from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.test import TestCase, override_settings
from django.urls import path, reverse
from django.utils.timezone import now
from django.views.decorators.csrf import csrf_protect
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView

from config.urls import urlpatterns as project_urls


class ProtectedView(APIView):
    def post(self, request):
        if "name" not in request.data:
            raise ValidationError({"name": ["이름을 입력해 주세요."]})
        return Response({"ok": True})


@csrf_protect
def anonymous_write(request):
    raise AssertionError("A request without a CSRF token must be rejected first.")


urlpatterns = [
    *project_urls,
    path("api/v1/test/protected/", ProtectedView.as_view()),
    path("api/v1/test/anonymous/", anonymous_write),
]


@override_settings(ROOT_URLCONF=__name__)
class ApiFoundationTests(TestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = get_user_model().objects.create_user(username="test-user", nickname="테스터")
        self.protected_url = "/api/v1/test/protected/"

    def csrf_token(self):
        response = self.client.get(reverse("accounts:csrf"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        return response.cookies["csrftoken"].value

    def test_csrf_cookie_is_available_to_anonymous_clients(self):
        self.assertTrue(self.csrf_token())

    def test_anonymous_session_gets_401(self):
        response = self.client.post(self.protected_url, {})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "AUTHENTICATION_REQUIRED")

    def test_inactive_session_gets_401(self):
        self.client.force_login(self.user)
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        response = self.client.post(self.protected_url, {})
        self.assertEqual(response.status_code, 401)

    def test_session_write_without_csrf_gets_403(self):
        self.client.force_login(self.user)
        response = self.client.post(self.protected_url, {"name": "가상 장소"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")

    def test_anonymous_write_can_enforce_csrf_with_django_decorator(self):
        response = self.client.post("/api/v1/test/anonymous/", {})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")

    def test_authenticated_write_with_csrf_succeeds(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.protected_url, {"name": "가상 장소"}, HTTP_X_CSRFTOKEN=self.csrf_token()
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True})

    def test_validation_error_includes_fields_and_request_id(self):
        self.client.force_login(self.user)
        response = self.client.post(self.protected_url, {}, HTTP_X_CSRFTOKEN=self.csrf_token())
        self.assertEqual(response.status_code, 400)
        payload = response.json()
        self.assertEqual(payload["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("name", payload["error"]["fields"])
        self.assertTrue(payload["request_id"])


    def test_logout_revokes_session_and_clears_the_cookie(self):
        password = "River!Oak_6492"
        self.user.set_password(password)
        self.user.save(update_fields=["password"])
        login_response = self.client.post(
            reverse("accounts:login"),
            {"username": self.user.username, "password": password},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(),
        )
        self.assertEqual(login_response.status_code, 200)
        session_cookie = settings.SESSION_COOKIE_NAME
        session_key = login_response.cookies[session_cookie].value
        csrf_token = login_response.cookies[settings.CSRF_COOKIE_NAME].value

        response = self.client.post(reverse("accounts:logout"), HTTP_X_CSRFTOKEN=csrf_token)

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertEqual(response.cookies[session_cookie].value, "")
        self.assertEqual(response.cookies[session_cookie]["max-age"], 0)
        self.assertFalse(Session.objects.filter(session_key=session_key).exists())
        protected = self.client.post(self.protected_url, {}, HTTP_X_CSRFTOKEN=csrf_token)
        self.assertEqual(protected.status_code, 401)

        other_client = APIClient(enforce_csrf_checks=True)
        other_client.cookies[session_cookie] = session_key
        protected = other_client.post(self.protected_url, {}, HTTP_X_CSRFTOKEN=csrf_token)
        self.assertEqual(protected.status_code, 401)

    def test_logout_ends_only_the_current_session(self):
        self.client.force_login(self.user)
        other_client = APIClient(enforce_csrf_checks=True)
        other_client.force_login(self.user)
        other_session_key = other_client.session.session_key

        response = self.client.post(reverse("accounts:logout"), HTTP_X_CSRFTOKEN=self.csrf_token())

        self.assertEqual(response.status_code, 204)
        self.assertTrue(Session.objects.filter(session_key=other_session_key).exists())

    def test_logout_rejects_csrf_failures_without_ending_session(self):
        self.client.force_login(self.user)
        session_key = self.client.session.session_key
        token = self.csrf_token()
        invalid_requests = [
            {},
            {"HTTP_X_CSRFTOKEN": "invalid"},
            {"HTTP_X_CSRFTOKEN": token, "HTTP_ORIGIN": "https://foreign.example"},
        ]

        for headers in invalid_requests:
            response = self.client.post(reverse("accounts:logout"), **headers)
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        self.assertTrue(Session.objects.filter(session_key=session_key).exists())

    def test_logout_rejects_anonymous_requests(self):
        response = self.client.post(reverse("accounts:logout"), HTTP_X_CSRFTOKEN=self.csrf_token())

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "AUTHENTICATION_REQUIRED")

    def test_logout_rejects_expired_sessions(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        session_key = self.client.session.session_key
        Session.objects.filter(session_key=session_key).update(expire_date=now())

        response = self.client.post(reverse("accounts:logout"), HTTP_X_CSRFTOKEN=token)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "AUTHENTICATION_REQUIRED")

    def test_logout_does_not_accept_get(self):
        self.client.force_login(self.user)
        session_key = self.client.session.session_key

        response = self.client.get(reverse("accounts:logout"))

        self.assertEqual(response.status_code, 405)
        self.assertTrue(Session.objects.filter(session_key=session_key).exists())
