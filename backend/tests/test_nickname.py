from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APITestCase


class NicknameUniquenessTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.owner = User.objects.create_user(username="nick-owner", nickname="Traveler")
        cls.other = User.objects.create_user(username="nick-other", nickname="바다 여행자")
        cls.gone = User.objects.create_user(username="nick-gone", nickname="떠난 여행자", is_active=False)

    def setUp(self):
        cache.clear()

    def check(self, nickname):
        return self.client.get(reverse("accounts:nickname-check"), {"nickname": nickname})

    def signup(self, nickname):
        return self.client.post(reverse("accounts:signup"), {
            "username": "nick-new", "nickname": nickname, "password": "Synthetic-pass-4821!",
        }, format="json")

    def rename(self, user, nickname):
        self.client.force_authenticate(user)
        return self.client.patch(reverse("accounts:me"), {"nickname": nickname}, format="json")

    def assert_taken(self, response):
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("nickname", response.data["error"]["fields"])

    def test_signup_rejects_taken_nickname_ignoring_case_spaces_and_deactivation(self):
        for nickname in ("Traveler", "  traveler  ", "떠난 여행자"):
            self.assert_taken(self.signup(nickname))
        self.assertFalse(get_user_model().objects.filter(username="nick-new").exists())
        self.assertEqual(self.signup("새 여행자").status_code, 201)

    def test_rename_rejects_another_members_nickname(self):
        self.assert_taken(self.rename(self.other, "TRAVELER"))
        self.other.refresh_from_db()
        self.assertEqual(self.other.nickname, "바다 여행자")

    def test_own_nickname_stays_editable(self):
        self.assertEqual(self.rename(self.owner, "Traveler").status_code, 200)
        self.assertEqual(self.rename(self.owner, "TRAVELER").status_code, 200)

    def test_existing_duplicate_can_keep_its_nickname(self):
        twin = get_user_model().objects.create_user(username="nick-twin", nickname="Traveler")
        self.assertEqual(self.rename(twin, "Traveler").status_code, 200)

    def test_check_reports_availability_without_login_or_changes(self):
        for nickname, available in (("  traveler ", False), ("떠난 여행자", False), ("새 여행자", True)):
            response = self.check(nickname)
            self.assertEqual((response.status_code, response.data), (200, {"available": available}))
        self.assertEqual(get_user_model().objects.count(), 3)

    def test_check_rejects_empty_or_long_nickname(self):
        for nickname in ("", "   ", "가" * 51):
            self.assert_taken(self.check(nickname))

    def test_check_is_rate_limited(self):
        for _ in range(30):
            self.assertEqual(self.check("새 여행자").status_code, 200)
        self.assertEqual(self.check("새 여행자").status_code, 429)


class UsernameCheckTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        get_user_model().objects.create_user(username="taken-id", nickname="합성")

    def setUp(self):
        cache.clear()

    def check(self, username):
        return self.client.get(reverse("accounts:username-check"), {"username": username})

    def test_reports_availability_with_the_same_rule_as_signup(self):
        for username, available in (("taken-id", False), (" taken-id ", False), ("free-id", True)):
            response = self.check(username)
            self.assertEqual((response.status_code, response.data), (200, {"available": available}))
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_rejects_malformed_username(self):
        for username in ("", "has space", "a" * 151):
            response = self.check(username)
            self.assertEqual(response.status_code, 400, response.data)
            self.assertIn("username", response.data["error"]["fields"])

    def test_is_rate_limited(self):
        for _ in range(30):
            self.assertEqual(self.check("free-id").status_code, 200)
        self.assertEqual(self.check("free-id").status_code, 429)

    def test_check_does_not_count_the_members_own_nickname(self):
        member = get_user_model().objects.create_user(username="self-check", nickname="SelfName")
        url = reverse("accounts:nickname-check")
        self.assertFalse(self.client.get(url, {"nickname": "selfname"}).json()["available"])
        self.client.force_login(member)
        self.assertTrue(self.client.get(url, {"nickname": "selfname"}).json()["available"])
