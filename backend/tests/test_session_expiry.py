from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase


class SessionExpiryTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="expiry-user", nickname="합성", password="Synthetic-pass-4821!")

    def setUp(self):
        response = self.client.post(reverse("accounts:login"),
                                    {"username": "expiry-user", "password": "Synthetic-pass-4821!"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies[settings.SESSION_COOKIE_NAME]["max-age"], 7200)

    def set_remaining(self, delta):
        Session.objects.filter(pk=self.client.session.session_key).update(expire_date=timezone.now() + delta)

    def test_request_within_two_hours_starts_the_time_again(self):
        self.set_remaining(timedelta(minutes=1))
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 200)
        expire_date = Session.objects.get(pk=self.client.session.session_key).expire_date
        self.assertGreater(expire_date, timezone.now() + timedelta(minutes=119))

    def test_expired_session_requires_login_again(self):
        self.set_remaining(timedelta(seconds=-1))
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 401)
