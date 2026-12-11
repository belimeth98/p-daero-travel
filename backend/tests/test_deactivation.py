from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.sessions.models import Session
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import TravelProfile

User = get_user_model()


class DeactivationTests(TestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    @classmethod
    def setUpTestData(cls):
        cls.password = "  Cedar!Field_8241  "
        cls.user = User.objects.create_user(
            username="retiring-traveler", nickname="합성 여행자", password=cls.password,
        )
        cls.other = User.objects.create_user(username="other-traveler", nickname="다른 여행자")

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.url = reverse("accounts:deactivation")
        self.payload = {"password": self.password, "confirm": True}

    def csrf_token(self, client=None):
        client = self.client if client is None else client
        response = client.get(reverse("accounts:csrf"))
        return response.cookies[settings.CSRF_COOKIE_NAME].value

    def deactivate(self, payload, token, *, origin="http://testserver"):
        return self.client.post(
            self.url, payload, format="json", HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN=origin,
        )

    def test_deactivation_terminates_session_and_preserves_related_records(self):
        profile = TravelProfile.objects.create(user=self.user, priority="TIME")
        self.client.force_login(self.user)
        session_key = self.client.session.session_key
        response = self.deactivate(self.payload, self.csrf_token())

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response.cookies[settings.SESSION_COOKIE_NAME]["max-age"], 0)
        self.assertFalse(Session.objects.filter(session_key=session_key).exists())
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertTrue(TravelProfile.objects.filter(pk=profile.pk, user=self.user, priority="TIME").exists())
        self.other.refresh_from_db()
        self.assertTrue(self.other.is_active)

    def test_deactivation_blocks_another_device_and_relogin(self):
        self.client.force_login(self.user)
        other_device = APIClient(enforce_csrf_checks=True)
        other_device.force_login(self.user)
        token = self.csrf_token(other_device)
        self.assertEqual(other_device.get(reverse("accounts:me")).status_code, 200)

        self.assertEqual(self.deactivate(self.payload, self.csrf_token()).status_code, 204)
        self.assertEqual(other_device.get(reverse("accounts:me")).status_code, 401)
        self.assertEqual(other_device.get(reverse("accounts:travel-profile")).status_code, 401)
        forbidden_write = other_device.patch(
            reverse("accounts:me"), {"nickname": "수정 시도"},
            format="json", HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(forbidden_write.status_code, 401)
        relogin = other_device.post(
            reverse("accounts:login"),
            {"username": self.user.username, "password": self.password},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(other_device),
        )
        self.assertEqual(relogin.status_code, 401)
        self.assertEqual(relogin.json()["error"]["code"], "AUTHENTICATION_REQUIRED")

    def test_deactivation_rejects_wrong_password_without_ending_session(self):
        self.client.force_login(self.user)
        session_key = self.client.session.session_key
        wrong_password = self.password.strip()
        response = self.deactivate({**self.payload, "password": wrong_password}, self.csrf_token())

        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json()["error"]["fields"])
        self.assertNotIn(wrong_password, response.content.decode())
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertEqual(self.client.session.session_key, session_key)
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 200)

    def test_deactivation_requires_json_true_and_a_password(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        for confirmation in (False, "true", 1, None):
            with self.subTest(confirmation=confirmation):
                response = self.deactivate({**self.payload, "confirm": confirmation}, token)
                self.assertEqual(response.status_code, 400)
                self.assertIn("confirm", response.json()["error"]["fields"])
        response = self.deactivate({}, token)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()["error"]["fields"]), {"password", "confirm"})
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_deactivation_rejects_injected_owner_fields(self):
        self.client.force_login(self.user)
        response = self.deactivate({**self.payload, "user_id": self.other.pk}, self.csrf_token())

        self.assertEqual(response.status_code, 400)
        self.assertIn("user_id", response.json()["error"]["fields"])
        self.assertEqual(User.objects.filter(is_active=True).count(), 2)

    def test_deactivation_requires_an_active_session(self):
        response = self.deactivate(self.payload, self.csrf_token())
        self.assertEqual(response.status_code, 401)
        self.client.force_login(self.user)
        token = self.csrf_token()
        self.assertEqual(self.deactivate(self.payload, token).status_code, 204)
        self.assertEqual(self.deactivate(self.payload, token).status_code, 401)

    def test_deactivation_enforces_csrf_and_allows_only_post(self):
        self.client.force_login(self.user)
        missing_token = self.client.post(self.url, self.payload, format="json")
        other_origin = self.deactivate(self.payload, self.csrf_token(), origin="https://foreign.example")
        for response in (missing_token, other_origin):
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_deactivation_rejects_a_concurrently_changed_password(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        new_hash = make_password("Switched!Lake_5271")

        def verify_then_change(raw_password, encoded):
            User.objects.filter(pk=self.user.pk).update(password=new_hash)
            return check_password(raw_password, encoded)

        with patch("accounts.views.check_password", side_effect=verify_then_change):
            response = self.deactivate(self.payload, token)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "CONFLICT")
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertEqual(self.user.password, new_hash)

    def test_deactivation_rolls_back_when_session_cleanup_fails(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        with patch("accounts.views.logout", side_effect=RuntimeError("Synthetic session cleanup failure")):
            with self.assertRaises(RuntimeError):
                self.deactivate(self.payload, token)

        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 200)
