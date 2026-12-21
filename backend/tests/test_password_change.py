from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()


class PasswordChangeTests(TestCase):
    old = "Cedar!Field_8241"
    new = "Maple#River_5937"

    def setUp(self):
        self.user = User.objects.create_user(username="changing-traveler", nickname="합성 여행자", password=self.old)
        self.client = APIClient(enforce_csrf_checks=True)
        self.url = reverse("accounts:password")

    def token(self, client=None):
        client = client or self.client
        return client.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value

    def change(self, payload, token=None):
        return self.client.post(self.url, payload, format="json", HTTP_X_CSRFTOKEN=token or self.token(),
                                HTTP_ORIGIN="http://testserver")

    def body(self, **changes):
        return {"current_password": self.old, "new_password": self.new, **changes}

    def test_change_keeps_this_session_and_signs_out_other_devices(self):
        self.client.force_login(self.user)
        other = APIClient()
        other.force_login(self.user)
        response = self.change(self.body())
        self.assertEqual(response.status_code, 204)
        self.user.refresh_from_db()
        self.assertTrue(check_password(self.new, self.user.password))
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 200)
        self.assertEqual(other.get(reverse("accounts:me")).status_code, 401)
        fresh = APIClient()
        self.assertEqual(fresh.post(reverse("accounts:login"), {"username": "changing-traveler", "password": self.old},
                                    format="json").status_code, 401)

    def test_wrong_current_or_weak_or_same_password_changes_nothing(self):
        self.client.force_login(self.user)
        for payload, field in ((self.body(current_password="Wrong!Pass_1234"), "current_password"),
                               (self.body(new_password="12345678"), "new_password"),
                               (self.body(new_password="short"), "new_password"),
                               (self.body(new_password=self.old), "new_password")):
            response = self.change(payload)
            self.assertEqual(response.status_code, 400, payload)
            self.assertIn(field, str(response.json()))
        self.user.refresh_from_db()
        self.assertTrue(check_password(self.old, self.user.password))

    def test_requires_login_csrf_and_known_fields_only(self):
        self.assertEqual(self.client.post(self.url, self.body(), format="json").status_code in (401, 403), True)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(self.url, self.body(), format="json").status_code, 403)
        self.assertEqual(self.change(self.body(username="x")).status_code, 400)
        self.assertEqual(self.change({"new_password": self.new}).status_code, 400)
