from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from community.models import Post, PostImage

User = get_user_model()


def photo(name="photo.jpg", size=(40, 30), color="green", **options):
    with Image.new("RGB", size, color) as image, BytesIO() as output:
        image.save(output, format="JPEG", **options)
        return SimpleUploadedFile(name, output.getvalue(), content_type="image/jpeg")


class PostImageTests(TestCase):
    def setUp(self):
        self.media = Path(self.enterContext(TemporaryDirectory(prefix="pdaero-post-images-")))
        self.enterContext(override_settings(MEDIA_ROOT=self.media))
        self.author = User.objects.create_user(username="writer", nickname="작성자")
        self.other = User.objects.create_user(username="other", nickname="다른 사람")
        self.post = Post.objects.create(author=self.author, board_type="REVIEW", title="후기", body="내용")
        self.url = f"/api/v1/posts/{self.post.pk}/images/"

    def client_for(self, user=None):
        client = APIClient()
        if user:
            client.force_login(user)
        return client

    def upload(self, *files, user=None):
        return self.client_for(user or self.author).post(self.url, {"images": list(files)}, format="multipart")

    def files(self):
        return sorted(self.media.glob("post_images/*"))

    def load(self, url, user=None):
        response = self.client_for(user).get(url, HTTP_ACCEPT="image/*")
        if response.status_code == 200:
            response.body = b"".join(response.streaming_content)
        return response

    def test_upload_keeps_order_and_the_first_photo_is_the_cover(self):
        response = self.upload(photo(color="red"), photo(color="blue"))
        self.assertEqual(response.status_code, 201, response.data)
        ids = [row["id"] for row in response.json()]
        self.upload(photo())
        detail = self.client_for().get(f"/api/v1/posts/{self.post.pk}/").json()
        listed = self.client_for().get("/api/v1/posts/").json()["results"][0]
        self.assertEqual([row["id"] for row in detail["images"]][:2], ids)
        self.assertEqual(listed["images"], detail["images"])
        self.assertEqual(len(detail["images"]), 3)

    def test_stored_photo_is_resized_webp_without_metadata(self):
        exif = Image.Exif()
        exif[0x010F] = "private-camera"
        response = self.upload(photo(size=(2400, 1200), exif=exif.tobytes()))
        served = self.load(response.json()[0]["url"])
        self.assertEqual(served["Content-Type"], "image/webp")
        self.assertIn("no-store", served["Cache-Control"])
        with Image.open(BytesIO(served.body)) as stored:
            self.assertEqual(stored.size, (1600, 800))
            self.assertFalse(dict(stored.getexif()))
        self.assertNotIn(b"private-camera", served.body)

    def test_only_the_author_can_add_or_remove_photos(self):
        image_id = self.upload(photo()).json()[0]["id"]
        for user, expected in ((None, 401), (self.other, 403)):
            client = self.client_for(user)
            self.assertEqual(client.post(self.url, {"images": [photo()]}, format="multipart").status_code, expected)
            self.assertEqual(client.delete(f"{self.url}{image_id}/").status_code, expected)
        self.assertEqual(PostImage.objects.count(), 1)

    def test_upload_requires_csrf_for_a_session(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.author)
        self.assertEqual(client.post(self.url, {"images": [photo()]}, format="multipart").status_code, 403)
        self.assertEqual(self.files(), [])

    def test_invalid_batch_saves_nothing(self):
        broken = SimpleUploadedFile("note.jpg", b"not an image", content_type="image/jpeg")
        big = SimpleUploadedFile("big.jpg", b"0" * (5 * 1024 * 1024 + 1), content_type="image/jpeg")
        for files in ((photo(), broken), (big,), (photo(size=(4001, 4000)),), ()):
            self.assertEqual(self.upload(*files).status_code, 400)
        self.assertEqual(PostImage.objects.count(), 0)
        self.assertEqual(self.files(), [])

    def test_a_post_holds_at_most_ten_photos(self):
        self.assertEqual(self.upload(*[photo() for _ in range(11)]).status_code, 400)
        self.assertEqual(self.upload(*[photo() for _ in range(9)]).status_code, 201)
        self.assertEqual(self.upload(photo(), photo()).status_code, 400)
        self.assertEqual(self.upload(photo()).status_code, 201)
        self.assertEqual(PostImage.objects.count(), 10)
        self.assertEqual(len(self.files()), 10)

    def test_private_removed_and_inactive_posts_hide_photos(self):
        url = self.upload(photo()).json()[0]["url"]
        Post.objects.filter(pk=self.post.pk).update(visibility="PRIVATE")
        self.assertEqual(self.load(url, self.author).status_code, 200)
        self.assertEqual(self.load(url).status_code, 404)
        self.assertEqual(self.load(url, self.other).status_code, 404)
        Post.objects.filter(pk=self.post.pk).update(visibility="REMOVED")
        self.assertEqual(self.load(url, self.author).status_code, 404)
        Post.objects.filter(pk=self.post.pk).update(visibility="PUBLIC")
        User.objects.filter(pk=self.author.pk).update(is_active=False)
        self.assertEqual(self.load(url).status_code, 404)

    def test_deleting_a_photo_or_the_post_removes_the_files(self):
        first, second = self.upload(photo(), photo()).json()
        client = self.client_for(self.author)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(client.delete(f"{self.url}{first['id']}/").status_code, 204)
        self.assertEqual(len(self.files()), 1)
        detail = client.get(f"/api/v1/posts/{self.post.pk}/").json()
        self.assertEqual(detail["images"], [second])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(client.delete(f"/api/v1/posts/{self.post.pk}/").status_code, 204)
        self.assertEqual(self.files(), [])

    def test_photos_are_not_writable_through_the_post_body(self):
        response = self.client_for(self.author).patch(
            f"/api/v1/posts/{self.post.pk}/", {"images": []}, format="json")
        self.assertEqual(response.status_code, 400)
