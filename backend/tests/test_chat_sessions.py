from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from assistant.models import ChatSession
from trips.models import Trip

from .test_trips import TripApiTestCase


class ChatSessionTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.sessions_url = reverse("ai-session-list")

    def session_url(self, pk):
        return reverse("ai-session-detail", args=[pk])

    def test_create_and_read_only_owned_sessions(self):
        trip = self.create_trip()
        other = ChatSession.objects.create(user=self.other, title="다른 회원의 대화")
        response = self.client.post(self.sessions_url, {"trip_id": trip["id"], "title": "  서울 여행 문의  "},
                                    format="json")
        self.assertEqual(response.status_code, 201, response.data)
        data = response.json()
        self.assertEqual(data["trip_id"], trip["id"])
        self.assertEqual(data["title"], "서울 여행 문의")
        self.assertEqual(ChatSession.objects.get(pk=data["id"]).user, self.user)
        self.assertEqual(self.client.get(self.sessions_url).data["count"], 1)
        self.assertEqual(self.client.get(self.session_url(other.pk)).status_code, 404)
        self.assertEqual(self.client.patch(self.session_url(other.pk), {"title": "변경"}, format="json").status_code, 404)

    def test_trip_ownership_and_immutable_fields(self):
        foreign = Trip.objects.create(user=self.other, title="비공개 여행", duration_days=1,
                                      base_currency=self.krw)
        response = self.client.post(self.sessions_url, {"trip_id": foreign.pk}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("trip_id", response.data["error"]["fields"])
        response = self.client.post(self.sessions_url, {"user": self.other.pk}, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client.post(self.sessions_url, {}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data["title"])
        url = self.session_url(response.data["id"])
        self.assertEqual(self.client.patch(url, {"trip_id": None}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {}, format="json").status_code, 400)
        change = self.client.patch(url, {"title": "새 제목"}, format="json")
        self.assertEqual(change.status_code, 200, change.data)
        self.assertEqual(change.data["title"], "새 제목")
        self.assertEqual(self.client.patch(url, {"title": None}, format="json").status_code, 200)
        self.assertEqual(self.client.put(url, {"title": "변경"}, format="json").status_code, 405)

    def test_expired_chat_is_hidden_and_trip_deletion_detaches_session(self):
        trip = self.create_trip()
        expired = ChatSession.objects.create(user=self.user, expires_at=timezone.now() - timedelta(seconds=1))
        retained = ChatSession.objects.create(user=self.user, trip_id=trip["id"])
        response = self.client.delete(self.trip_url(trip), HTTP_IF_MATCH='"1"')
        self.assertEqual(response.status_code, 204)
        self.assertIsNone(self.client.get(self.session_url(retained.pk)).data["trip_id"])
        self.assertEqual(self.client.get(self.session_url(expired.pk)).status_code, 404)
        self.assertEqual(self.client.get(self.sessions_url).data["count"], 1)

    def test_sessions_require_session_csrf_and_no_cache(self):
        browser = APIClient(enforce_csrf_checks=True)
        self.assertEqual(browser.get(self.sessions_url).status_code, 401)
        browser.force_login(self.user)
        self.assertEqual(browser.post(self.sessions_url, {}, format="json").status_code, 403)
        token = browser.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
        response = browser.post(self.sessions_url, {}, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn("no-store", response["Cache-Control"])
