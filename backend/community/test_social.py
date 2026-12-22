from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from .models import Challenge, ChallengeParticipation, Comment, Follow, Post, PostLike


class SocialTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="author", nickname="작가", email="a@example.test")
        cls.reader = get_user_model().objects.create_user(username="reader", nickname="독자")
        cls.post = Post.objects.create(author=cls.owner, title="공개", body="글", board_type="FREE")
        cls.private = Post.objects.create(author=cls.owner, title="비밀", body="숨김", board_type="FREE",
                                          visibility="PRIVATE")
        cls.root = f"/api/v1/users/{cls.owner.pk}/"
        cls.follow = cls.root + "follow/"
        cls.url = f"/api/v1/posts/{cls.post.pk}/"

    def test_public_only(self):
        profile = self.client.get(self.root)
        self.assertEqual(profile.data["post_count"], 1)
        self.assertEqual(set(profile.data), {"id","nickname","avatar_url","is_self","following","follower_count",
                                             "following_count","post_count","course_count"})
        rows = self.client.get("/api/v1/posts/", {"author_id": self.owner.pk}).data
        self.assertEqual([r["id"] for r in rows["results"]], [self.post.pk])
        self.assertEqual(self.client.get(self.root + "followers/").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/posts/?following=true").status_code, 401)
        self.assertEqual(self.client.put(self.follow).status_code, 401)
        self.assertEqual(self.client.put(self.url + "like/").status_code, 401)

    def test_follow_and_feed(self):
        self.client.force_login(self.reader)
        own = f"/api/v1/users/{self.reader.pk}/"
        self.assertEqual(self.client.put(own + "follow/").status_code, 400)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Follow.objects.create(follower=self.owner, following=self.owner)
        for _ in range(2):
            self.assertTrue(self.client.put(self.follow).data["following"])
        self.assertEqual(Follow.objects.count(), 1)
        self.assertEqual(self.client.get(self.root).data["follower_count"], 1)
        self.assertEqual(self.client.get(self.root+"followers/").data["results"][0]["id"], self.reader.pk)
        self.assertEqual(self.client.get(own+"following/").data["results"][0]["id"], self.owner.pk)
        self.assertEqual(self.client.get("/api/v1/posts/?following=true").data["count"], 1)
        for _ in range(2):
            self.assertEqual(self.client.delete(self.follow).status_code, 204)
        self.assertEqual(self.client.get("/api/v1/posts/?following=true").data["count"], 0)

    def test_authors_cannot_like_their_own_post_and_old_self_likes_are_not_counted(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.put(self.url + "like/").status_code, 400)
        self.assertFalse(PostLike.objects.exists())
        PostLike.objects.create(user=self.owner, post=self.post)
        self.assertEqual(self.client.get(self.url).data["like_count"], 0)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.put(self.url + "like/").data["like_count"], 1)

    def test_like_and_comment_counts_do_not_multiply(self):
        self.client.force_login(self.reader)
        for author in [self.reader, self.owner]:
            Comment.objects.create(author=author, post=self.post, body="반가워요")
        other = get_user_model().objects.create_user(username="third", nickname="손님")
        PostLike.objects.create(user=other, post=self.post)
        for _ in range(2):
            self.assertEqual(self.client.put(self.url+"like/").data["like_count"], 2)
        item = self.client.get(self.url).data
        self.assertTrue(item["liked"])
        self.assertEqual((item["like_count"], item["comment_count"]), (2, 2))
        self.assertEqual(self.client.put(f"/api/v1/posts/{self.private.pk}/like/").status_code, 404)
        for _ in range(2):
            self.assertEqual(self.client.delete(self.url+"like/").status_code, 204)
        self.assertFalse(self.client.get(self.url).data["liked"])
        self.assertEqual(self.client.get(self.url).data["like_count"], 1)

    def test_deactivation(self):
        self.client.force_login(self.reader)
        self.client.put(self.follow)
        self.owner.is_active = False
        self.owner.save()
        self.assertEqual(self.client.get(self.root).status_code, 404)
        self.assertEqual(self.client.put(self.follow).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/users/{self.reader.pk}/following/").data["count"], 0)

    def test_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.reader)
        for url in [self.follow, self.url + "like/"]:
            self.assertEqual(client.put(url).status_code, 403)
        self.assertEqual(client.post("/api/v1/challenges/", {}).status_code, 403)
        token = client.get("/api/v1/auth/csrf/").cookies["csrftoken"].value
        self.assertEqual(client.put(self.follow, HTTP_X_CSRFTOKEN=token).status_code, 200)


class ChallengeTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]
    root = "/api/v1/challenges/"

    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="challenge", nickname="개설자")
        self.other = get_user_model().objects.create_user(username="guest", nickname="참여자")
        self.client.force_login(self.owner)
        today = timezone.localdate()
        self.form = {"title":"여행", "description":"함께 여행해요", "start_date":str(today),
                     "end_date":str(today + timedelta(days=3)), "country_code":"KR",
                     "timezone":"Asia/Seoul", "target_count":3}
        created = self.client.post(self.root, self.form, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        self.url = self.root + str(created.data["id"]) + "/"
        self.join = self.url + "participation/"

    def test_access_and_ownership(self):
        self.client.logout()
        for url in (self.root, self.url):
            self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.client.put(self.join).status_code, 401)
        self.client.force_login(self.other)
        self.assertEqual(self.client.patch(self.url, {"title":"교체"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(self.url).status_code, 403)
        self.assertEqual(self.client.get(self.root+"?status=MINE").data["count"], 0)
        self.assertEqual(Challenge.objects.get().title, "여행")

    def test_edit_delete_before_join(self):
        data = self.client.patch(self.url, {"country_code":None, "target_count":5}, format="json").data
        self.assertEqual(data["target_count"], 5)
        self.assertIsNone(data["country_code"])
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertEqual(self.client.put(self.join).status_code, 404)

    def test_invalid(self):
        for change in [{"start_date":"2099-01-01","end_date":"2000-01-01"}, {"timezone":"Not/AZone"},
                       {"country_code":"XX"}, {"target_count":0}, {"creator_id":self.other.pk},
                       {"status":"COMPLETED"}, {"title":" "}, {"goal_type":"UNKNOWN"}]:
            self.assertEqual(self.client.post(self.root, {**self.form, **change}, format="json").status_code, 400)
        self.assertEqual(self.client.get(self.root+"?status=OTHER").status_code, 400)
        self.assertEqual(Challenge.objects.count(), 1)

    def test_join_cancel_and_locks(self):
        self.client.force_login(self.other)
        for _ in range(2):
            result = self.client.put(self.join)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.data["participant_count"], 1)
        self.assertEqual(ChallengeParticipation.objects.count(), 1)
        self.assertEqual(self.client.get(self.root+"?status=JOINED").data["count"], 1)
        data = self.client.get(self.url).data
        self.assertTrue(data["joined"])
        self.assertNotIn("completed", data)
        self.assertNotIn("progress", data)
        self.assertEqual(self.client.get(self.url+"progress/").status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.patch(self.url, {"target_count":20}, format="json").status_code, 409)
        self.assertEqual(self.client.delete(self.url).status_code, 409)
        self.assertEqual(self.client.patch(self.url, {"title":"수정"}, format="json").status_code, 200)
        self.client.force_login(self.other)
        for _ in range(2):
            self.assertEqual(self.client.delete(self.join).status_code, 204)
        self.assertFalse(self.client.get(self.url).data["joined"])
        self.assertEqual(self.client.get(self.root+"?status=JOINED").data["count"], 0)
        self.assertEqual(self.client.put(self.join).status_code, 200)

    def test_timezone_boundary(self):
        Challenge.objects.update(start_date=date(2027,1,1), end_date=date(2027,1,1))
        for moment, status in [
            (datetime(2026,12,31,14,59,tzinfo=UTC),"UPCOMING"),
            (datetime(2026,12,31,15,tzinfo=UTC),"ACTIVE"),
            (datetime(2027,1,1,15,tzinfo=UTC),"CLOSED"),
        ]:
            with patch("community.challenges.current_time", return_value=moment):
                self.assertEqual(self.client.get(self.url).data["status"], status)
                self.assertEqual(self.client.get(self.root + "?status=" + status).data["count"], 1)
                self.assertEqual(self.client.put(self.join).status_code, 200 if status == "ACTIVE" else 400)
