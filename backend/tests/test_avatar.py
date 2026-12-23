from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image, PngImagePlugin
from rest_framework.test import APIClient

User = get_user_model()


class AvatarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="avatar-owner", nickname="사진 여행자")
        cls.other = User.objects.create_user(username="another-user", nickname="다른 여행자")

    def setUp(self):
        self.media = Path(self.enterContext(TemporaryDirectory(prefix="pdaero-avatar-test-")))
        self.enterContext(override_settings(MEDIA_ROOT=self.media))
        self.client = APIClient(enforce_csrf_checks=True)
        self.url = reverse("accounts:avatar")

    def csrf_token(self):
        response = self.client.get(reverse("accounts:csrf"))
        return response.cookies[settings.CSRF_COOKIE_NAME].value

    def upload(self, photo, token, **fields):
        return self.client.put(
            self.url, {"avatar": photo, **fields}, format="multipart", HTTP_X_CSRFTOKEN=token,
        )

    def image(self, *, size=(80, 40), color="blue", image_format="PNG", **options):
        with Image.new("RGB", size, color) as photo, BytesIO() as output:
            photo.save(output, format=image_format, **options)
            return SimpleUploadedFile(
                "original." + image_format.lower(), output.getvalue(),
                content_type="image/" + image_format.lower(),
            )

    def avatar_files(self):
        return set((self.media / "avatars").glob("*.png"))

    def test_accounts_without_a_photo_get_the_default_avatar_marker(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:me"))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["avatar_url"])
        self.assertEqual(self.client.get(self.url, HTTP_ACCEPT="image/png").status_code, 404)

    def test_upload_is_normalized_and_served_as_a_private_png(self):
        self.client.force_login(self.user)
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Comment", "synthetic private metadata")
        response = self.upload(self.image(size=(1024, 256), pnginfo=metadata), self.csrf_token())

        self.assertEqual(response.status_code, 200)
        photo_url = response.json()["avatar_url"]
        self.assertTrue(photo_url.startswith(self.url + "?v="))
        self.assertEqual(self.client.get(reverse("accounts:me")).json()["avatar_url"], photo_url)
        file_response = self.client.get(photo_url, HTTP_ACCEPT="image/png")
        self.assertEqual(file_response.status_code, 200)
        self.assertEqual(file_response["Content-Type"], "image/png")
        self.assertIn("no-store", file_response["Cache-Control"])
        with Image.open(BytesIO(b"".join(file_response.streaming_content))) as photo:
            self.assertEqual(photo.size, (512, 128))
            self.assertEqual(photo.format, "PNG")
            self.assertNotIn("Comment", photo.info)
        self.assertTrue(file_response.closed)

        unauthenticated = APIClient().get(photo_url, HTTP_ACCEPT="image/png")
        self.assertEqual(unauthenticated.status_code, 401)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(photo_url, HTTP_ACCEPT="image/png").status_code, 404)

    def test_replacement_returns_a_new_url_and_removes_the_previous_file_on_commit(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        first = self.upload(self.image(), token)
        self.assertEqual(first.status_code, 200)
        original = self.avatar_files()
        self.assertEqual(len(original), 1)

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            second = self.upload(self.image(color="red", image_format="JPEG"), token)
            self.assertEqual(second.status_code, 200)
            self.assertEqual(len(self.avatar_files()), 2)

        self.assertEqual(len(callbacks), 1)
        self.assertEqual(len(self.avatar_files()), 1)
        self.assertFalse(original & self.avatar_files())
        self.assertNotEqual(first.json()["avatar_url"], second.json()["avatar_url"])
        self.other.refresh_from_db()
        self.assertFalse(self.other.avatar)

    def test_upload_rejects_invalid_and_oversized_images(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        invalid_uploads = [
            SimpleUploadedFile("invalid.png", b"not an image", content_type="image/png"),
            SimpleUploadedFile("vector.svg", b'<svg xmlns="http://www.w3.org/2000/svg"/>',
                               content_type="image/svg+xml"),
            SimpleUploadedFile("too-large.png", b"." * (5 * 1024 * 1024 + 1), content_type="image/png"),
            self.image(size=(4001, 4000)),
        ]
        for photo in invalid_uploads:
            with self.subTest(photo=photo.name):
                response = self.upload(photo, token)
                self.assertEqual(response.status_code, 400)
                self.assertIn("avatar", response.json()["error"]["fields"])
        self.assertFalse(self.avatar_files())

    def test_upload_checks_session_csrf_and_owner_fields(self):
        token = self.csrf_token()
        self.assertEqual(self.upload(self.image(), token).status_code, 401)
        self.client.force_login(self.user)
        response = self.client.put(self.url, {"avatar": self.image()}, format="multipart")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        response = self.upload(self.image(), self.csrf_token(), user_id=self.other.pk)
        self.assertEqual(response.status_code, 400)
        self.assertIn("user_id", response.json()["error"]["fields"])
        self.assertFalse(self.avatar_files())

    def test_my_account_patch_cannot_write_avatar_url(self):
        self.client.force_login(self.user)
        response = self.client.patch(
            reverse("accounts:me"), {"avatar_url": "/other/"},
            format="json", HTTP_X_CSRFTOKEN=self.csrf_token(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("avatar_url", response.json()["error"]["fields"])

    def test_update_failure_preserves_previous_avatar_and_cleans_new_file(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        first = self.upload(self.image(), token)
        self.assertEqual(first.status_code, 200)
        original = self.avatar_files()

        with patch("accounts.views.User.objects.filter") as user_filter:
            user_filter.return_value.update.side_effect = DatabaseError("Synthetic upload failure")
            with self.assertRaises(DatabaseError):
                self.upload(self.image(color="red"), token)

        self.assertEqual(self.avatar_files(), original)
        self.assertEqual(self.client.get(reverse("accounts:me")).json()["avatar_url"], first.json()["avatar_url"])

    def test_conflicting_replacement_discards_new_file(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        self.assertEqual(self.upload(self.image(), token).status_code, 200)
        original = self.avatar_files()
        with patch("accounts.views.User.objects.filter") as user_filter:
            user_filter.return_value.update.return_value = 0
            response = self.upload(self.image(color="red"), token)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.avatar_files(), original)

    def test_delete_removes_the_photo_and_allows_a_new_upload(self):
        self.client.force_login(self.user)
        token = self.csrf_token()
        self.assertEqual(self.upload(self.image(), token).status_code, 200)
        self.assertEqual(self.client.delete(self.url).status_code, 403)
        self.assertEqual(len(self.avatar_files()), 1)

        for _ in range(2):  # Deleting again is harmless.
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.delete(self.url, HTTP_X_CSRFTOKEN=token)
            self.assertEqual(response.status_code, 200)
            self.assertIsNone(response.json()["avatar_url"])
        self.assertFalse(self.avatar_files())
        self.assertEqual(self.client.get(self.url).status_code, 404)

        self.assertEqual(self.upload(self.image(color="red"), token).status_code, 200)
        self.assertEqual(len(self.avatar_files()), 1)

    def test_delete_requires_login(self):
        response = self.client.delete(self.url, HTTP_X_CSRFTOKEN=self.csrf_token())
        self.assertEqual(response.status_code, 401)
