"""1차 테스트 기록 TC-001·002·004: 일찍 끝내기 조건, 동선 묶음, 하루 구성 힌트."""
import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from assistant.condition_rules import early_end_days_in
from assistant.models import AIProposal
from assistant.schedule_hints import area_numbers, far_apart_days, target_per_day
from destinations.models import Destination

from . import test_trip_consult as consult_tests

consult_reply = consult_tests.consult_reply


def place(pk, lat, lon):
    return SimpleNamespace(pk=pk, latitude=Decimal(str(lat)) if lat is not None else None,
                           longitude=Decimal(str(lon)) if lon is not None else None)


class EarlyEndParsingTests(SimpleTestCase):
    def test_reads_the_day_in_the_same_clause_only(self):
        self.assertEqual(early_end_days_in("1일차는 길게, 3일차는 일찍 끝내 주세요", 3), ([3], []))
        self.assertEqual(early_end_days_in("마지막 날은 일찍 마무리하고 싶어요", 4), ([4], []))

    def test_cancellation_and_unrelated_text_are_not_conditions(self):
        self.assertEqual(early_end_days_in("3일차는 일찍 끝내지 말아 주세요", 3), ([], [3]))
        self.assertEqual(early_end_days_in("내일 일찍 일어나요", 3), ([], []))
        self.assertEqual(early_end_days_in("9일차는 일찍 끝내 주세요", 3), ([], []))


class ScheduleHintTests(SimpleTestCase):
    def test_nearby_places_share_an_area_and_missing_coordinates_are_left_out(self):
        rows = [place(1, 35.1587, 129.1604), place(2, 35.1631, 129.1635), place(3, 35.0980, 128.9660), place(4, None, None)]
        self.assertEqual(area_numbers(rows), {1: 1, 2: 1, 3: 2})

    def test_far_apart_places_on_one_day_are_flagged_more_strictly_when_walking_less(self):
        added = [(1, place(1, 35.1587, 129.1604)), (1, place(2, 35.0980, 128.9660)), (2, place(3, 35.1587, 129.1604))]
        self.assertEqual(far_apart_days(added, False), [1])
        mid = [(1, place(1, 35.1587, 129.1604)), (1, place(2, 35.1100, 129.0400))]
        self.assertEqual(far_apart_days(mid, False), [])
        self.assertEqual(far_apart_days(mid, True), [1])

    def test_daily_target_follows_pace_and_the_twelve_change_limit(self):
        self.assertEqual(target_per_day("RELAXED", 3), 3)
        self.assertEqual(target_per_day("BALANCED", 3), 4)
        self.assertEqual(target_per_day("ACTIVE", 3), 4)
        self.assertEqual(target_per_day("ACTIVE", 1), 6)
        self.assertEqual(target_per_day("BALANCED", 10), 1)


class DraftQualityTests(consult_tests.TripConsultTests):
    def add(self, ref, day, start, end, order=1):
        return {"action": "ADD", "ref": ref, "day_index": day, "sort_order": order, "start": start, "end": end}

    def test_early_finish_request_becomes_a_condition_even_if_the_model_omits_it(self):
        self.provider.reply.return_value = consult_reply("3일차를 일찍 끝낼게요.")
        result = self.consult("3일차는 일찍 끝내주세요")
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["conditions"]["early_end_days"], [3])
        self.assertEqual(result.data["conditions"]["early_end_by"], "15:00")

    def test_conditions_can_be_edited_and_out_of_range_days_are_dropped(self):
        self.consult("3일차는 일찍 끝내주세요")
        self.session.refresh_from_db()
        edited = self.client.patch(self.conditions_url(), {"expected_revision": self.session.conditions_revision,
                                                           "early_end_days": [2, 9]}, format="json")
        self.assertEqual(edited.status_code, 200, edited.data)
        self.assertEqual(edited.data["early_end_days"], [2])

    def test_draft_tells_the_model_the_limit_and_warns_when_a_late_place_is_added(self):
        self.consult("3일차는 일찍 끝내주세요")
        late = json.dumps({"candidates": [{"changes": [self.add("D1", 3, "13:00", "16:00")]}]})
        with patch("assistant.proposals.request_reply", return_value=late) as gms:
            result = self.draft()
        self.assertEqual(result.status_code, 201, result.data)
        sent = self.sent(gms.call_args.args[0])
        self.assertIn('"early_end_days": [3]', sent)
        self.assertIn('"early_end_by": "15:00"', sent)
        self.assertIn('"target_additions_per_day"', sent)
        self.assertIn('"visit_minutes"', sent)
        self.assertEqual(AIProposal.objects.get().constraints["early_end_days"], [3])
        self.assertIn("EARLY_END_NOT_MET", result.data["proposal"]["candidates"][0]["warnings"])

    def test_no_warning_when_the_early_day_finishes_in_time(self):
        self.consult("3일차는 일찍 끝내주세요")
        ok = json.dumps({"candidates": [{"changes": [self.add("D1", 3, "10:00", "11:30")]}]})
        with patch("assistant.proposals.request_reply", return_value=ok):
            result = self.draft()
        self.assertNotIn("EARLY_END_NOT_MET", result.data["proposal"]["candidates"][0]["warnings"])

    def test_distant_places_on_one_day_are_warned_and_coordinates_never_reach_the_model(self):
        self.consult()
        Destination.objects.filter(pk=self.place.pk).update(latitude=Decimal("35.158700"), longitude=Decimal("129.160400"))
        far = Destination.objects.create(provider="TOURAPI", external_id="synthetic-far", city=self.seoul,
                                         name="합성 먼 장소", category_code="ATTRACTION",
                                         latitude=Decimal("35.098000"), longitude=Decimal("128.966000"))
        output = json.dumps({"candidates": [{"changes": [self.add("D1", 2, "10:00", "11:30"),
                                                         self.add("D2", 2, "13:00", "14:30", order=2)]}]})
        with patch("assistant.proposals.request_reply", return_value=output) as gms:
            result = self.draft()
        self.assertEqual(result.status_code, 201, result.data)
        sent = self.sent(gms.call_args.args[0])
        self.assertIn('"area"', sent)
        for forbidden in ("35.1587", "129.1604", "35.098", "128.966", far.name):
            self.assertNotIn(forbidden, sent)
        self.assertIn("FAR_APART_SAME_DAY", result.data["proposal"]["candidates"][0]["warnings"])


# 상담 테스트 기반 클래스의 시험은 여기서 다시 돌리지 않는다(같은 준비 코드만 재사용).
for _name in [n for n in dir(consult_tests.TripConsultTests) if n.startswith("test_") and n not in DraftQualityTests.__dict__]:
    setattr(DraftQualityTests, _name, None)
