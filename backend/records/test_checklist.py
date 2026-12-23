import os
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from destinations.models import City
from trips.models import Trip


class ChecklistTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="owner15", nickname="작성자")
        self.other = get_user_model().objects.create_user(username="other15", nickname="다른회원")
        self.trip = Trip.objects.create(user=self.owner, title="개인 제목", base_currency_id="KRW",
                                       duration_days=3, start_date=timezone.localdate() + timedelta(days=2))
        city = City.objects.create(country_id="JP", name_ko="합성도시", city_key="checkcity", timezone="Asia/Tokyo")
        self.trip.cities.create(city=city, visit_order=1)
        self.root = f"/api/v1/trips/{self.trip.pk}/checklist"
        self.client.force_login(self.owner)

    def summary(self):
        return self.client.get(self.root + "-summary/").data

    def test_progress_changes_and_duplicates(self):
        self.assertEqual(self.summary()["progress"], 0)
        self.assertEqual(self.client.post(self.root + "/", {"label": "   "}).status_code, 400)
        item = self.client.post(self.root + "/", {"label": "USB 케이블"}, format="json")
        self.assertEqual(item.status_code, 201, item.data)
        self.assertEqual(self.client.post(self.root + "/", {"label": " usb  케이블 "}).status_code, 400)
        self.assertTrue(self.summary()["reminder"])
        url = self.root + f"/{item.data['id']}/"
        self.assertEqual(self.client.patch(url, {"label": "선", "is_done": True}, format="json").status_code, 200)
        self.assertEqual(self.summary()["progress"], 100)
        self.assertFalse(self.summary()["reminder"])
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.summary()["total"], 0)

    def test_private(self):
        item = self.trip.checklist.create(label="비공개")
        self.client.force_login(self.other)
        for part in ["/", f"/{item.pk}/", "-summary/"]:
            self.assertEqual(self.client.get(self.root + part).status_code, 404)
        for part in ["/", "/bulk-add/", "-recommendations/"]:
            self.assertEqual(self.client.post(self.root + part, {"label":"침범"}).status_code, 404)
        self.assertEqual(self.client.delete(self.root + f"/{item.pk}/").status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(self.root + "/").status_code, 401)

    def set_departure(self, day):
        Trip.objects.filter(pk=self.trip.pk).update(start_date=day)

    def labels(self, **payload):
        return [row["label"] for row in self.client.post(self.root + "-recommendations/", payload, format="json").data["items"]]

    def test_recommendations_follow_the_departure_season(self):
        self.set_departure(date(2027, 1, 10))
        winter = self.client.post(self.root + "-recommendations/", {"activities": ["WATER"]}, format="json")
        self.assertEqual(winter.data["season"], "겨울")
        self.assertIn("핫팩", [row["label"] for row in winter.data["items"]])
        self.assertNotIn("수영복", [row["label"] for row in winter.data["items"]])
        self.assertTrue(any("물놀이" in note for note in winter.data["notes"]))
        self.set_departure(date(2027, 7, 20))
        summer = self.labels(activities=["WATER"])
        self.assertIn("수영복", summer)
        self.assertIn("선크림", summer)
        self.assertNotIn("핫팩", summer)
        self.set_departure(None)
        self.assertEqual(self.client.post(self.root + "-recommendations/", {}, format="json").data["season"], None)

    def test_similar_items_are_not_suggested_or_added_twice(self):
        self.set_departure(date(2027, 7, 20))
        self.client.post(self.root + "/", {"label": "여권 대신 신분증"}, format="json")
        self.client.post(self.root + "/", {"label": "여벌 옷"}, format="json")
        suggested = self.labels()
        self.assertNotIn("신분증", suggested)
        self.assertNotIn("갈아입을 옷", suggested)
        self.assertIn("여권 유효기간 확인", suggested)
        added = self.client.post(self.root + "/bulk-add/", {"items": [
            {"label": "신분증"}, {"label": "갈아입을 옷"}, {"label": "휴대폰 충전기"}, {"label": "충전기"}]}, format="json")
        self.assertEqual(added.data["duplicates"], ["신분증", "갈아입을 옷", "충전기"])
        self.assertEqual([row["label"] for row in added.data["items"]], ["휴대폰 충전기"])

    def test_only_selected_saved_and_bulk_is_atomic(self):
        self.set_departure(date(2027, 7, 20))
        res = self.client.post(self.root + "-recommendations/", {"activities": ["WATER"]}, format="json")
        self.assertTrue(res.data["international"])
        self.assertIn("수영복", [row["label"] for row in res.data["items"]])
        self.assertEqual(self.summary()["total"], 0)
        bulk = self.root + "/bulk-add/"
        self.assertEqual(self.client.post(bulk, {"items":[{"label":"옷"}, {"label":" "}]}, format="json").status_code, 400)
        self.assertEqual(self.summary()["total"], 0)
        added = self.client.post(bulk, {"items":[{"label":"옷"}, {"label":" 옷 "}]}, format="json")
        self.assertEqual(added.data["duplicates"], ["옷"])
        self.assertEqual(self.summary()["total"], 1)

    @patch.dict(os.environ, GMS_BASE_URL="https://gms.ssafy.io/gmsapi/api.openai.com/v1/responses",
                GMS_API_KEY="example", GMS_MODEL="test")
    @patch("integrations.adapters.shared.chat.JsonClient.request")
    def test_ai_consent_selection_and_fallback(self, mock):
        url = self.root + "-recommendations/"
        self.client.post(url, {}, format="json")
        mock.assert_not_called()
        mock.return_value = {"status": "completed", "output": [{
            "type": "message", "status": "completed", "role": "assistant",
            "content": [{"type": "output_text", "text": '{"items":["우비","우비"]}'}],
        }]}
        data = self.client.post(url, {"use_ai": True}, format="json").data
        self.assertTrue(data["ai_available"])
        self.assertNotIn(self.trip.title, str(mock.call_args))
        self.assertEqual([x["label"] for x in data["items"] if x["source"] == "AI"], ["우비"])
        mock.return_value = {}
        self.assertFalse(self.client.post(url, {"use_ai": True}, format="json").data["ai_available"])
        self.assertEqual(self.summary()["total"], 0)
