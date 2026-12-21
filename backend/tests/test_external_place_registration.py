from datetime import timedelta
import json
from unittest.mock import patch

from django.db.models import F
from django.urls import reverse
from rest_framework.test import APIClient

from assistant.approval import snapshot
from assistant.models import AIProposal, TripGuide
from assistant.proposal_schema import Constraints
from assistant.proposals import generation_context
from community.courses import candidates
from destinations.models import Destination
from integrations.adapters.domestic.common import AdapterFailure
from integrations.policies import ProviderPolicy
from trips.models import Itinerary, Trip

from .test_trips import TripApiTestCase


class ExternalPlaceRegistrationTests(TripApiTestCase):
    place_id = "synthetic-google-registration-id"
    source_name = "저장하지 않는 합성 Google 장소명"
    source_address = "저장하지 않는 합성 주소"

    def setUp(self):
        super().setUp()
        self.trip = self.create_trip(city_ids=[self.seoul.pk, self.tokyo.pk])
        self.tid = self.trip["id"]
        self.url = reverse("external-place-itinerary", args=[self.tid])
        env = patch.dict("os.environ", {"GOOGLE_MAPS_SERVER_KEY": "synthetic-key"})
        env.start(); self.addCleanup(env.stop)
        http = patch("integrations.adapters.domestic.common.JsonClient.request")
        self.http = http.start(); self.addCleanup(http.stop)
        self.http.return_value = self.details()

    def details(self, **changes):
        return {"id": self.place_id, "displayName": {"text": self.source_name},
                "formattedAddress": self.source_address,
                "addressComponents": [{"types": ["country"], "shortText": "JP"}],
                "location": {"latitude": 35.68, "longitude": 139.76},
                "attributions": [{"provider": "合成 source", "providerUri": "https://example.com/source"}], **changes}

    def register(self, **changes):
        return self.client.post(self.url, {"expected_plan_version": 1, "google_place_id": self.place_id,
                                         "city_id": self.tokyo.pk, "day_index": 2, "confirm_location": True,
                                         **changes}, format="json")

    def detail_url(self, item):
        return reverse("itinerary-external-place", args=[self.tid, item.pk])

    def test_registration_persists_only_place_id_and_user_plan_with_ephemeral_preview(self):
        result = self.register(local_start_time="14:00", local_end_time="15:00")
        self.assertEqual(result.status_code, 201, result.data)
        item = Itinerary.objects.get()
        self.assertEqual(item.google_place_id, self.place_id)
        self.assertEqual(item.title, "Google 장소 방문")
        self.assertIsNone(item.destination_id)
        self.assertIsNone(item.private_note)
        self.assertEqual(item.city_id, self.tokyo.pk)
        self.assertEqual(item.day_index, 2)
        self.assertTrue(item.is_fixed)
        self.assertEqual(result.data["plan_version"], 2)
        self.assertTrue(Trip.objects.get(pk=self.tid).routes_need_recalculation)
        self.assertEqual(result.data["place_preview"]["results"][0]["name"], self.source_name)
        self.assertIn("no-store", result["Cache-Control"])
        self.assertFalse(Destination.objects.exists())
        self.assertFalse(TripGuide.objects.exists())
        self.assertFalse(AIProposal.objects.exists())
        persisted = str(list(Itinerary.objects.values()))
        self.assertNotIn(self.source_name, persisted)
        self.assertNotIn(self.source_address, persisted)
        self.assertEqual(self.http.call_args.args[0], f"https://places.googleapis.com/v1/places/{self.place_id}")
        self.assertIsNone(self.http.call_args.kwargs["body"])

    def test_untimed_registration_reload_and_fresh_details_do_not_rewrite_stored_title(self):
        self.assertEqual(self.register().status_code, 201)
        item = Itinerary.objects.get()
        self.assertIsNone(item.start_at)
        self.assertIsNone(item.end_at)
        read = self.client.get(reverse("itinerary-detail", args=[self.tid, item.pk]))
        self.assertEqual(read.data["google_place_id"], self.place_id)
        self.assertNotIn("place_preview", read.data)
        first = self.client.get(self.detail_url(item))
        self.assertEqual(first.status_code, 200)
        self.http.return_value = self.details(displayName={"text": "다시 조회한 합성 이름"})
        second = self.client.get(self.detail_url(item))
        self.assertEqual(second.data["results"][0]["name"], "다시 조회한 합성 이름")
        self.assertEqual(self.http.call_count, 3)
        self.assertIn("no-store", second["Cache-Control"])
        item.refresh_from_db()
        self.assertEqual(item.title, "Google 장소 방문")
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)

    def test_provider_failure_or_disappeared_place_keeps_registered_reference(self):
        self.register()
        item = Itinerary.objects.get()
        self.http.side_effect = AdapterFailure("AUTH_ERROR")
        self.assertEqual(self.client.get(self.detail_url(item)).status_code, 503)
        self.http.side_effect = None
        self.http.return_value = self.details(addressComponents=[{"types": ["country"], "shortText": "US"}])
        self.assertEqual(self.client.get(self.detail_url(item)).status_code, 404)
        item.refresh_from_db()
        self.assertEqual(item.google_place_id, self.place_id)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)

    def test_invalid_or_restricted_fields_fail_before_external_lookup(self):
        for changes in ({"name": self.source_name}, {"title": self.source_name}, {"address": self.source_address},
                        {"provider": "KAKAO_LOCAL"}, {"coordinate": {"latitude": 1, "longitude": 1}},
                        {"confirm_location": False}, {"google_place_id": "../bad"}, {"google_place_id": "X" * 256},
                        {"city_id": self.seoul.pk}, {"city_id": 99999}, {"day_index": 4},
                        {"local_start_time": "14:00", "local_end_time": "13:00"}):
            with self.subTest(changes=changes):
                self.assertEqual(self.register(**changes).status_code, 400)
        self.http.assert_not_called()
        self.assertFalse(Itinerary.objects.exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_lookup_rejects_forged_place_id_and_out_of_country_reference(self):
        self.http.return_value = self.details(id="another-id")
        self.assertEqual(self.register().status_code, 502)
        self.http.return_value = self.details(addressComponents=[{"types": ["country"], "shortText": "KR"}])
        self.assertEqual(self.register().status_code, 404)
        self.assertFalse(Itinerary.objects.exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_explicit_storage_policy_is_checked_without_contacting_provider(self):
        with patch("trips.external_places.PLACE_POLICY", ProviderPolicy()):
            result = self.register()
        self.assertEqual(result.status_code, 503)
        self.http.assert_not_called()
        self.assertFalse(Itinerary.objects.exists())

    def test_owner_session_and_csrf_are_required_for_registration_and_details(self):
        self.register()
        item = Itinerary.objects.get()
        self.http.reset_mock()
        self.client.force_login(self.other)
        self.assertEqual(self.register().status_code, 404)
        self.assertEqual(self.client.get(self.detail_url(item)).status_code, 404)
        self.client.logout()
        self.assertEqual(self.register().status_code, 401)
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.url, {}, format="json").status_code, 403)
        self.http.assert_not_called()

    def test_stale_and_repeated_submission_cannot_duplicate_registration(self):
        self.assertEqual(self.register(expected_plan_version=99).status_code, 409)
        self.http.assert_not_called()
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.register().status_code, 409)
        self.assertEqual(self.http.call_count, 1)
        self.assertEqual(Itinerary.objects.count(), 1)

    def test_trip_change_during_lookup_rejects_late_registration_without_writing_item(self):
        def changed(*args, **kwargs):
            Trip.objects.filter(pk=self.tid).update(plan_version=F("plan_version") + 1)
            return self.details()
        self.http.side_effect = changed
        self.assertEqual(self.register().status_code, 409)
        self.assertFalse(Itinerary.objects.exists())
        self.assertFalse(Destination.objects.exists())

    def test_provider_errors_rollback_registration_and_preserve_plan_version(self):
        for code, status in (("AUTH_ERROR", 503), ("RATE_LIMITED", 429), ("UPSTREAM_TIMEOUT", 504), ("INVALID_RESPONSE", 502)):
            self.http.side_effect = AdapterFailure(code, message="excluded raw response")
            result = self.register()
            self.assertEqual(result.status_code, status)
            self.assertNotIn("excluded", json.dumps(result.data))
            self.assertFalse(Itinerary.objects.exists())
            self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_regular_itinerary_write_cannot_inject_or_replace_external_reference(self):
        self.register()
        item = Itinerary.objects.get()
        url = reverse("itinerary-detail", args=[self.tid, item.pk])
        for changes in ({"google_place_id": "forged-id"}, {"city_id": self.seoul.pk}):
            result = self.client.patch(url, {"expected_plan_version": 2, "confirm": True, **changes}, format="json")
            self.assertEqual(result.status_code, 400)
        item.refresh_from_db()
        self.assertEqual(item.google_place_id, self.place_id)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)

    def test_delete_requires_fixed_item_confirmation_and_removes_reference(self):
        self.register()
        item = Itinerary.objects.get()
        url = reverse("itinerary-detail", args=[self.tid, item.pk])
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH="2").status_code, 400)
        self.assertEqual(self.client.delete(url + "?confirm=true", HTTP_IF_MATCH="2").status_code, 204)
        self.assertFalse(Itinerary.objects.exists())

    def test_ai_and_public_projections_do_not_include_external_content_or_place_id(self):
        self.register()
        trip = Trip.objects.get(pk=self.tid)
        items = list(trip.itineraries.all())
        context, _, _ = generation_context(trip, Constraints(), items)
        self.assertFalse(context["items"][0]["editable"])
        public_items = [row.__dict__ for _, row in candidates(trip)]
        text = str((context, snapshot(items), public_items))
        for value in (self.place_id, self.source_name, self.source_address):
            self.assertNotIn(value, text)

    def test_details_of_deleted_or_plain_itinerary_do_not_trigger_provider_lookup(self):
        self.register()
        item = Itinerary.objects.get()
        item.google_place_id = None
        item.save(update_fields=["google_place_id"])
        self.http.reset_mock()
        url = self.detail_url(item)
        self.assertEqual(self.client.get(url).status_code, 404)
        item.delete()
        self.assertEqual(self.client.get(url).status_code, 404)
        self.http.assert_not_called()

    def test_start_time_alone_defaults_to_one_hour(self):
        self.assertEqual(self.register(local_start_time="14:00").status_code, 201)
        item = Itinerary.objects.get()
        self.assertEqual(item.local_start_time.isoformat(), "14:00:00")
        self.assertEqual(item.local_end_time.isoformat(), "15:00:00")
        self.assertEqual(item.end_at - item.start_at, timedelta(hours=1))

    def test_no_time_stays_untimed(self):
        self.assertEqual(self.register().status_code, 201)
        item = Itinerary.objects.get()
        self.assertIsNone(item.local_end_time)
        self.assertIsNone(item.start_at)
