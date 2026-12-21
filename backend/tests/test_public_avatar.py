from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

User = get_user_model()


class PublicAvatarTests(TestCase):
    def setUp(self):
        media = Path(self.enterContext(TemporaryDirectory(prefix="pdaero-public-avatar-")))
        self.enterContext(override_settings(MEDIA_ROOT=media))
        self.user = User.objects.create_user(username="photo-owner", nickname="사진 여행자")
        self.bare = User.objects.create_user(username="no-photo", nickname="사진 없음")
        with Image.new("RGB", (40, 40), "green") as photo, BytesIO() as output:
            photo.save(output, format="PNG")
            self.user.avatar.save("seed.png", SimpleUploadedFile("seed.png", output.getvalue()), save=True)

    def test_profile_exposes_a_photo_url_that_anyone_can_load(self):
        anonymous = APIClient()
        url = anonymous.get(f"/api/v1/users/{self.user.pk}/").json()["avatar_url"]
        self.assertTrue(url.startswith(f"/api/v1/users/{self.user.pk}/avatar/?v="))
        response = anonymous.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertIn("no-store", response["Cache-Control"])
        b"".join(response.streaming_content)

    def test_member_without_a_photo_or_inactive_member_has_none(self):
        client = APIClient()
        self.assertIsNone(client.get(f"/api/v1/users/{self.bare.pk}/").json()["avatar_url"])
        self.assertEqual(client.get(f"/api/v1/users/{self.bare.pk}/avatar/").status_code, 404)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertEqual(client.get(f"/api/v1/users/{self.user.pk}/avatar/").status_code, 404)
        self.assertEqual(client.get(f"/api/v1/users/{self.user.pk}/").status_code, 404)
