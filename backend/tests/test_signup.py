from django.conf import settings
from django.contrib.auth import SESSION_KEY, get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.serializers import SignupSerializer

User = get_user_model()


class SignupTests(TestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.url = reverse("accounts:signup")
        self.payload = {
            "username": "weekend-traveler",
            "password": "  Film!Cobalt-train_492  ",
            "nickname": "주말여행자",
            "email": "traveler@example.com",
        }

    def signup(self, payload):
        token = self.client.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
        return self.client.post(self.url, payload, format="json", HTTP_X_CSRFTOKEN=token)

    def test_signup_creates_user_returns_safe_fields_and_logs_in(self):
        response = self.signup({**self.payload, "is_staff": True, "is_superuser": True})
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username=self.payload["username"])
        self.assertEqual(
            response.json(), {"id": user.pk, "username": user.username, "nickname": user.nickname}
        )
        self.assertEqual(user.email, self.payload["email"])
        self.assertTrue(user.check_password(self.payload["password"]))
        self.assertFalse(user.check_password(self.payload["password"].strip()))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertIn(settings.SESSION_COOKIE_NAME, self.client.cookies)
        self.assertEqual(self.client.session[SESSION_KEY], str(user.pk))
        self.assertTrue(response.cookies[settings.SESSION_COOKIE_NAME]['httponly'])
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(self.client.get(reverse('accounts:me')).json()['id'], user.pk)

    def test_signup_accepts_missing_email(self):
        self.payload.pop("email")
        response = self.signup(self.payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(User.objects.get(username=self.payload["username"]).email, "")

    def test_signup_requires_csrf_header_for_anonymous_request(self):
        self.client.get(reverse("accounts:csrf"))
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        self.assertFalse(User.objects.exists())

    def test_signup_rejects_foreign_origin_with_valid_csrf_token(self):
        token = self.client.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
        response = self.client.post(
            self.url, self.payload, format="json",
            HTTP_ORIGIN="https://foreign.example", HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        self.assertFalse(User.objects.exists())

    def test_signup_rejects_authenticated_user(self):
        user = User.objects.create_user(username="already-signed-up", nickname="가입한 사용자")
        self.client.force_login(user)
        response = self.signup(self.payload)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "ALREADY_AUTHENTICATED")
        self.assertEqual(User.objects.count(), 1)

    def test_signup_reports_required_fields(self):
        response = self.signup({})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()["error"]["fields"]), {"username", "password", "nickname"})
        self.assertFalse(User.objects.exists())

    def test_signup_rejects_invalid_username_blank_nickname_and_invalid_email(self):
        response = self.signup({
            **self.payload, "username": "이름 공백", "nickname": "  ", "email": "invalid"
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()["error"]["fields"]), {"username", "nickname", "email"})
        self.assertFalse(User.objects.exists())

    def test_signup_applies_configured_password_validators(self):
        for password in ("12345678", "abcdefgh", "weekend-traveler"):
            with self.subTest(password=password):
                response = self.signup({**self.payload, "password": password})
                self.assertEqual(response.status_code, 400)
                self.assertIn("password", response.json()["error"]["fields"])
        self.assertFalse(User.objects.exists())

    def test_signup_rejects_duplicate_normalized_username(self):
        User.objects.create_user(username="weekend-traveler", nickname="기존 여행자")
        for username in ("weekend-traveler", "ｗeekend-traveler"):
            with self.subTest(username=username):
                response = self.signup({**self.payload, "username": username})
                self.assertEqual(response.status_code, 400)
                self.assertIn("username", response.json()["error"]["fields"])
        self.assertEqual(User.objects.count(), 1)

    def test_signup_rechecks_length_after_normalization(self):
        response = self.signup({**self.payload, "username": "ﬃ" * 70})
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.json()["error"]["fields"])
        self.assertFalse(User.objects.exists())

    def test_signup_reports_username_taken_between_validation_and_insert(self):
        serializer = SignupSerializer(data=self.payload)
        serializer.is_valid(raise_exception=True)
        User.objects.create_user(username=self.payload["username"], nickname="먼저 생성된 계정")

        with self.assertRaises(ValidationError) as raised:
            serializer.save()

        self.assertEqual(raised.exception.get_codes(), {"username": ["unique"]})
        self.assertEqual(User.objects.count(), 1)


    def test_signup_rotates_anonymous_session_and_csrf_token(self):
        anonymous = self.client.session
        anonymous['signup_flow'] = 'kept'
        anonymous.save()
        old_session = anonymous.session_key
        old_csrf = self.client.get(reverse('accounts:csrf')).cookies[settings.CSRF_COOKIE_NAME].value
        response = self.client.post(self.url, self.payload, format='json', HTTP_X_CSRFTOKEN=old_csrf)
        self.assertEqual(response.status_code, 201)
        self.assertNotEqual(response.cookies[settings.SESSION_COOKIE_NAME].value, old_session)
        new_csrf = response.cookies[settings.CSRF_COOKIE_NAME].value
        self.assertNotEqual(new_csrf, old_csrf)
        self.assertEqual(self.client.session['signup_flow'], 'kept')
        stale = self.client.patch(reverse('accounts:me'), {'nickname': '수정'}, format='json', HTTP_X_CSRFTOKEN=old_csrf)
        self.assertEqual(stale.status_code, 403)
        latest = self.client.patch(reverse('accounts:me'), {'nickname': '수정'}, format='json', HTTP_X_CSRFTOKEN=new_csrf)
        self.assertEqual(latest.status_code, 200)

    def test_failed_signup_does_not_authenticate_or_create_account(self):
        response = self.signup({**self.payload, 'password': '12345678'})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(self.client.get(reverse('accounts:me')).status_code, 401)
        self.assertFalse(User.objects.exists())
