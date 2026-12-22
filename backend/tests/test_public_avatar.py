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

    def test_relationship_lists_include_public_photos_without_private_fields(self):
        from community.models import Follow
        empty = User.objects.create_user(username="another-no-photo", nickname="기본 사진")
        inactive = User.objects.create_user(username="inactive", nickname="비활성", is_active=False)
        for user in (self.user, empty, inactive):
            Follow.objects.create(follower=user, following=self.bare)
            Follow.objects.create(follower=self.bare, following=user)
        client = APIClient()
        client.force_login(self.bare)
        profile_url = client.get(f"/api/v1/users/{self.user.pk}/").data['avatar_url']
        for relation in ('followers', 'following'):
            response = client.get(f"/api/v1/users/{self.bare.pk}/{relation}/", {'page_size': 10})
            self.assertEqual(response.status_code, 200)
            self.assertIn('no-store', response['Cache-Control'])
            self.assertEqual(response.data['count'], 2)
            people = {row['id']: row for row in response.data['results']}
            self.assertEqual(people[self.user.pk]['avatar_url'], profile_url)
            self.assertIsNone(people[empty.pk]['avatar_url'])
            self.assertEqual(set(people[self.user.pk]), {'id', 'nickname', 'following', 'avatar_url'})
            self.assertTrue(people[self.user.pk]['following'])

    def test_relationship_pagination_keeps_ten_rows_and_requires_login(self):
        from community.models import Follow
        for number in range(12):
            user = User.objects.create_user(username=f"synthetic-follow-{number}", nickname=f"합성 여행자 {number}")
            Follow.objects.create(follower=self.bare, following=user)
        client = APIClient()
        url = f"/api/v1/users/{self.bare.pk}/following/"
        self.assertEqual(client.get(url).status_code, 401)
        client.force_login(self.bare)
        first = client.get(url, {'page_size': 10, 'page': 1}).data
        second = client.get(url, {'page_size': 10, 'page': 2}).data
        self.assertEqual((first['count'], len(first['results']), len(second['results'])), (12, 10, 2))
        self.assertFalse({row['id'] for row in first['results']} & {row['id'] for row in second['results']})
        self.assertTrue(first['next'])
        self.assertFalse(second['next'])
