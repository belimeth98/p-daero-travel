from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient, APITestCase

from destinations.models import Destination
from .models import Comment, Post


class CommunityTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.writer = get_user_model().objects.create_user(username="writer", nickname="작가")
        cls.reader = get_user_model().objects.create_user(username="reader", nickname="독자")
        cls.post = Post.objects.create(author=cls.writer, title="기차", body="목적지", board_type="FREE")
        cls.private = Post.objects.create(author=cls.writer, title="비밀", body="기차", board_type="FREE",
                                          visibility="PRIVATE")
        cls.url = f"/api/v1/posts/{cls.post.pk}/"
        cls.comments = cls.url + "comments/"
        cls.payload = {"board_type": "REVIEW", "title": "여행 후기", "body": "즐거웠어요."}

    def test_public_search_filters_visibility_and_identity(self):
        Post.objects.create(author=self.writer, title="삭제", body="기차", board_type="FREE", visibility="REMOVED")
        response = self.client.get("/api/v1/posts/", {"search": "기차", "board_type": "FREE", "page_size": 1})
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertFalse(row["is_author"])
        self.assertNotIn("email", row)
        self.assertEqual(row["author_nickname"], "작가")
        self.assertIsNone(row["author_avatar_url"])
        self.assertEqual(self.client.get("/api/v1/posts/?mine=true").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/posts/?board_type=OTHER").status_code, 400)
        self.assertEqual(self.client.get("/api/v1/posts/?board_type=REVIEW").data["count"], 0)

    def test_private_post_is_only_visible_to_writer_and_closed_to_comments(self):
        url = f"/api/v1/posts/{self.private.pk}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url+"comments/", {"body": "test"}).status_code, 404)
        self.client.force_login(self.writer)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/posts/?mine=true").data["count"], 2)
        self.assertEqual(self.client.get(url+"comments/").status_code, 404)
        self.assertEqual(self.client.patch(url, {"visibility": "PUBLIC"}).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_guest_csrf_and_ownership(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertEqual(client.post("/api/v1/posts/", self.payload).status_code, 401)
        self.assertEqual(client.post(self.comments, {"body": "test"}).status_code, 401)
        client.force_login(self.reader)
        self.assertEqual(client.post("/api/v1/posts/", self.payload).status_code, 403)
        token = client.get("/api/v1/auth/csrf/").cookies["csrftoken"].value
        client.credentials(HTTP_X_CSRFTOKEN=token)
        result = client.post("/api/v1/posts/", self.payload, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertTrue(result.data["is_author"])
        self.assertEqual(client.patch(self.url, {"title": "other"}).status_code, 403)
        self.assertEqual(client.delete(self.url).status_code, 403)
        self.assertEqual(client.put(self.url, self.payload).status_code, 405)

    def test_two_members_comment_scope_and_cascade(self):
        self.client.force_login(self.reader)
        created = self.client.post(self.comments, {"body": "댓글"})
        self.assertEqual(created.status_code, 201)
        url = self.comments + str(created.data["id"]) + "/"
        self.assertEqual(self.client.patch(url, {"body": "수정"}).data["body"], "수정")
        self.assertEqual(self.client.get(self.url).data["comment_count"], 1)
        other = Post.objects.create(author=self.reader, title="다른 글", body="내용", board_type="FREE")
        self.assertEqual(self.client.delete(f"/api/v1/posts/{other.pk}/comments/{created.data['id']}/").status_code, 404)
        self.client.force_login(self.writer)
        self.assertEqual(self.client.get(self.comments).data["results"][0]["body"], "수정")
        self.assertEqual(self.client.patch(url, {"body": "타인"}).status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.assertEqual(self.client.patch(self.url, {"title": "새 제목"}).status_code, 200)
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertFalse(Comment.objects.exists())
        self.assertEqual(self.client.get(self.comments).status_code, 404)

    def test_author_deletes_own_comment_and_cannot_spoof_identity(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(self.comments, {"body": "test", "author": self.writer.pk}).status_code, 400)
        self.assertEqual(self.client.post(self.comments, {"body": "   "}).status_code, 400)
        obj = self.client.post(self.comments, {"body": "댓글"}).data
        self.assertEqual(self.client.delete(self.comments + str(obj["id"]) + "/").status_code, 204)
        self.assertFalse(Comment.objects.exists())

    def test_review_without_available_place_remains_editable(self):
        self.client.force_login(self.writer)
        place = Destination.objects.create(provider="TOURAPI", external_id="97", name="합성 전시관")
        payload = {**self.payload, "destination_id": place.pk}
        created = self.client.post("/api/v1/posts/", payload, format="json")
        url = f"/api/v1/posts/{created.data['id']}/"
        self.assertEqual(self.client.get(url).data["destination_id"], place.pk)
        place.is_active = False
        place.save(update_fields=["is_active"])
        self.client.force_login(self.reader)
        self.assertIsNone(self.client.get(url).data["destination_id"])
        rows = self.client.get("/api/v1/posts/?board_type=REVIEW").data["results"]
        self.assertIsNone(rows[0]["destination_id"])
        self.client.force_login(self.writer)
        response = self.client.patch(url, {**payload, "visibility": "PRIVATE"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(response.data["destination_id"])
        self.assertEqual(Post.objects.get(pk=created.data["id"]).destination_id, place.pk)
        self.assertEqual(self.client.patch(url, {"destination_id": None}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(url, {"destination_id": place.pk}, format="json").status_code, 400)

    def test_member_actions_accept_options_without_modifying_relationships(self):
        self.client.force_login(self.reader)
        for path in (self.url + "like/", f"/api/v1/users/{self.writer.pk}/follow/",
                     "/api/v1/challenges/1/participation/", "/api/v1/courses/1/copies/"):
            with self.subTest(path=path):
                result = self.client.options(path)
                self.assertEqual(result.status_code, 200)
                self.assertIn("OPTIONS", result["Allow"])
        self.assertEqual(self.client.get(self.url).data["like_count"], 0)
        self.assertFalse(self.writer.incoming_follows.exists())

    def test_validation_and_catalog(self):
        self.client.force_login(self.writer)
        place = Destination.objects.create(provider="TOURAPI", external_id="99", name="합성 장소")
        url = "/api/v1/posts/"
        for invalid in [{"author_id": self.reader.pk}, {"visibility": "REMOVED"}, {"body": " "},
                        {"title": "x"*201}, {"board_type": "FREE", "destination_id": place.pk}]:
            self.assertEqual(self.client.post(url, {**self.payload, **invalid}, format="json").status_code, 400)
        self.assertEqual(self.client.post(url, {**self.payload, "destination_id": place.pk}).status_code, 201)
        place.is_active = False
        place.save()
        self.assertEqual(self.client.post(url, {**self.payload, "destination_id": place.pk}).status_code, 400)

    def test_knowhow_board_is_gone(self):
        self.client.force_authenticate(self.writer)
        self.assertEqual(self.client.post("/api/v1/posts/", {**self.payload, "board_type": "KNOWHOW"}).status_code, 400)
        self.assertEqual(self.client.patch(self.url, {"board_type": "KNOWHOW"}).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/posts/", {"board_type": "KNOWHOW"}).status_code, 400)


class FixtureTests(APITestCase):
    def test_repeated_demo_load(self):
        for _ in range(2):
            call_command("loaddata", str(Path(settings.BASE_DIR)/"fixtures/community.json"), verbosity=0)
        self.assertEqual(Post.objects.count(), 3)
        self.assertEqual(Comment.objects.count(), 3)
        self.assertEqual(get_user_model().objects.count(), 2)
        self.assertTrue(all(not u.has_usable_password() for u in get_user_model().objects.all()))
        self.assertTrue(all(c.author_id != c.post.author_id for c in Comment.objects.all()))
