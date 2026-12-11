from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import path, reverse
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
