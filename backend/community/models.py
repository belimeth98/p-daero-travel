from django.conf import settings
from django.db import models


class Post(models.Model):
    class Board(models.TextChoices):
        REVIEW = "REVIEW", "여행 후기"
        KNOWHOW = "KNOWHOW", "여행 노하우"
        FREE = "FREE", "자유 게시판"

    class Visibility(models.TextChoices):
        PUBLIC = "PUBLIC", "공개"
        PRIVATE = "PRIVATE", "비공개"
        REMOVED = "REMOVED", "삭제됨"

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="posts")
    board_type = models.CharField(max_length=16, choices=Board.choices)
    title = models.CharField(max_length=200)
    body = models.TextField()
    visibility = models.CharField(max_length=16, choices=Visibility.choices, default=Visibility.PUBLIC)
    destination = models.ForeignKey("destinations.Destination", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="posts")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "post"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["visibility", "-created_at", "-id"], name="post_visibility_recent")]
        constraints = [
            models.CheckConstraint(condition=models.Q(board_type__in=["REVIEW", "KNOWHOW", "FREE"]),
                                   name="post_valid_board"),
            models.CheckConstraint(condition=models.Q(visibility__in=["PUBLIC", "PRIVATE", "REMOVED"]),
                                   name="post_valid_visibility"),
        ]


class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="comments")
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "comment"
        ordering = ["created_at", "id"]
