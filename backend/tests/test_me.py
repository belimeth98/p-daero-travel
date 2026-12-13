from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.serializers import MyAccountSerializer

User = get_user_model()


class MyAccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="trail-user",
            nickname="산책 여행자",
            email="trail@example.com",
        )
        cls.other = User.objects.create_user(
            username="ocean-user",
            nickname="바다 여행자",
            email="ocean@example.com",
        )

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.url = reverse("accounts:me")

    def csrf_token(self):
        response = self.client.get(reverse("accounts:csrf"))
        return response.cookies[settings.CSRF_COOKIE_NAME].value

    def patch_account(self, payload, token, *, url=None, origin="http://testserver"):
        return self.client.patch(
            url or self.url,
            payload,
            format="json",
            HTTP_X_CSRFTOKEN=token,
            HTTP_ORIGIN=origin,
        )

    def test_get_returns_only_authenticated_users_profile(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url, {"id": self.other.pk})
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(
            response.json(),
            {
                "id": self.user.pk,
                "username": self.user.username,
                "nickname": self.user.nickname,
                "email": self.user.email,
                "avatar_url": None,
            },
        )

    def test_patch_saves_only_current_users_requested_field(self):
        self.client.force_login(self.user)
        response = self.patch_account(
            {"nickname": "  등산 여행자  "},
            self.csrf_token(),
            url=f"{self.url}?id={self.other.pk}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], self.user.pk)
        self.assertEqual(response.json()["nickname"], "등산 여행자")
        self.assertEqual(response.json()["email"], self.user.email)
        self.assertEqual(self.client.get(self.url).json(), response.json())
        self.other.refresh_from_db()
        self.assertEqual(self.other.nickname, "바다 여행자")

    def test_patch_sets_and_clears_optional_email(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        for email in ("new-trail@example.com", ""):
            with self.subTest(email=email):
                response = self.patch_account({"email": email}, token)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["email"], email)
                self.user.refresh_from_db()
                self.assertEqual(self.user.email, email)

    def test_patch_rejects_invalid_fields_before_saving_any_changes(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        attempts = [
            ({"nickname": "  ", "email": "new-trail@example.com"}, "nickname"),
            ({"nickname": "가" * 51}, "nickname"),
            ({"nickname": "새 닉네임", "email": "invalid-email"}, "email"),
            ({"email": None}, "email"),
        ]
        for payload, field in attempts:
            with self.subTest(field=field, payload=payload):
                response = self.patch_account(payload, token)
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json()["error"]["fields"])

        self.user.refresh_from_db()
        self.assertEqual(self.user.nickname, "산책 여행자")
        self.assertEqual(self.user.email, "trail@example.com")

    def test_patch_rejects_read_only_and_unrecognized_fields(self):
        self.client.force_login(self.user)
        disallowed = {
            "id": self.other.pk,
            "username": "other-username",
            "password": "synthetic-password",
            "is_staff": True,
            "is_active": False,
            "user_id": self.other.pk,
        }
        response = self.patch_account(
            {"nickname": "수정 시도", **disallowed},
            self.csrf_token(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()["error"]["fields"]), set(disallowed))
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "trail-user")
        self.assertEqual(self.user.nickname, "산책 여행자")
        self.assertFalse(self.user.is_staff)
        self.assertTrue(self.user.is_active)

    def test_get_and_patch_require_a_session(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        response = self.patch_account({"nickname": "수정 시도"}, self.csrf_token())
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "AUTHENTICATION_REQUIRED")

    def test_inactive_session_cannot_access_profile(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        User.objects.filter(pk=self.user.pk).update(is_active=False)

        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.patch_account({"nickname": "수정 시도"}, token).status_code, 401)

    def test_patch_requires_csrf_and_rejects_a_foreign_origin(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        payload = {"nickname": "수정 시도"}
        missing_token = self.client.patch(self.url, payload, format="json")
        foreign_origin = self.patch_account(payload, token, origin="https://foreign.example")

        for response in (missing_token, foreign_origin):
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        self.user.refresh_from_db()
        self.assertEqual(self.user.nickname, "산책 여행자")

    def test_put_is_not_allowed(self):
        self.client.force_login(self.user)
        response = self.client.put(
            self.url,
            {"nickname": "수정 시도"},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(),
        )
        self.assertEqual(response.status_code, 405)

    def test_patch_does_not_overwrite_fields_changed_after_the_user_was_loaded(self):
        user = User.objects.get(pk=self.user.pk)
        User.objects.filter(pk=user.pk).update(email="concurrent@example.com", is_active=False)
        serializer = MyAccountSerializer(user, data={"nickname": "새 닉네임"}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        user.refresh_from_db()
        self.assertEqual(user.nickname, "새 닉네임")
        self.assertEqual(user.email, "concurrent@example.com")
        self.assertFalse(user.is_active)
