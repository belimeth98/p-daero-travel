from assistant.models import TripGuide
from django.urls import reverse

from . import test_sqlite_concurrency as races


class TripGuideConcurrencyTests(races.SQLiteConcurrencyTests):
    # Reuse the real-connection race harness without duplicating its test cases.
    test_overlapping_identical_approvals_apply_once = None
    test_approval_and_cancellation_commit_one_result = None
    test_same_version_itinerary_edit_and_route_save_conflict_once = None
    test_cancellation_returns_404_if_trip_is_deleted_before_its_write = None

    def guide_request(self, revision, pace):
        return ("patch", reverse("trip-guide", args=[self.trip.pk]),
                {"expected_revision": revision, "purpose": "GENERATE", "step": 1,
                 "answers": {"pace": pace}, "skipped_steps": [], "paused": False, "finished": False},
                'UPDATE "trip"')

    def test_first_guide_save_from_two_tabs_creates_one_state(self):
        first, second = self.race(self.guide_request(0, "RELAXED"), self.guide_request(0, "ACTIVE"))
        self.assertEqual(sorted((first.status_code, second.status_code)), [200, 409])
        self.assertEqual(TripGuide.objects.count(), 1)
        self.assertEqual(TripGuide.objects.get().revision, 1)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.plan_version, 1)

    def test_existing_guide_save_does_not_overwrite_another_tab(self):
        TripGuide.objects.create(trip=self.trip, revision=4)
        first, second = self.race(self.guide_request(4, "RELAXED"), self.guide_request(4, "ACTIVE"))
        self.assertEqual(sorted((first.status_code, second.status_code)), [200, 409])
        self.assertEqual(TripGuide.objects.get().revision, 5)
