from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete, pre_delete
from django.dispatch import receiver
from django.core.validators import MinValueValidator

from destinations.validators import validate_timezone


class Post(models.Model):
    class Board(models.TextChoices):
        REVIEW = "REVIEW", "여행 후기"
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
            models.CheckConstraint(condition=models.Q(board_type__in=["REVIEW", "FREE"]),
                                   name="post_valid_board"),
            models.CheckConstraint(condition=models.Q(visibility__in=["PUBLIC", "PRIVATE", "REMOVED"]),
                                   name="post_valid_visibility"),
        ]


class PostImage(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="post_images/")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "post_image"
        # Upload order; the first one is the cover.
        ordering = ["id"]


@receiver(post_delete, sender=PostImage)
def delete_image_file(sender, instance, using, **kwargs):
    # Also runs for cascaded post deletion. A rolled-back delete keeps the file.
    name, storage = instance.image.name, instance.image.storage
    transaction.on_commit(lambda: storage.delete(name), using=using, robust=True)


class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="comments")
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "comment"
        ordering = ["created_at", "id"]


class SharedCourse(models.Model):
    post = models.OneToOneField(Post, related_name="course", on_delete=models.CASCADE)
    source_trip = models.ForeignKey("trips.Trip", on_delete=models.SET_NULL, null=True)
    duration_days = models.PositiveIntegerField()
    version = models.PositiveIntegerField(default=1)
    published_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "shared_course"
        ordering = ["-published_at", "-pk"]


@receiver(pre_delete, sender="trips.Trip")
def withdraw_courses(sender, instance, using, **kwargs):
    # Run inside the deletion transaction, before the source FK is cleared.
    Post.objects.using(using).filter(course__source_trip=instance).update(visibility=Post.Visibility.REMOVED)


class SharedCourseItem(models.Model):
    course = models.ForeignKey(SharedCourse, related_name="items", on_delete=models.CASCADE)
    city = models.ForeignKey("destinations.City", on_delete=models.PROTECT)
    destination = models.ForeignKey("destinations.Destination", on_delete=models.PROTECT, null=True)
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=8)
    day_index = models.PositiveIntegerField()
    end_day_index = models.PositiveIntegerField()
    sort_order = models.PositiveIntegerField()
    local_start_time = models.TimeField(null=True)
    local_end_time = models.TimeField(null=True)
    timezone = models.CharField(max_length=64)

    class Meta:
        db_table = "shared_course_item"
        ordering = ["day_index", "sort_order"]
        constraints = [
            models.UniqueConstraint(fields=["course", "day_index", "sort_order"], name="course_day_order"),
            models.CheckConstraint(condition=models.Q(kind__in=["VISIT", "ACTIVITY"]), name="course_plan_kind"),
        ]


class CourseCopy(models.Model):
    # One-way link avoids a migration cycle between community and trips.
    trip = models.OneToOneField("trips.Trip", related_name="course_copy", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    course = models.ForeignKey(SharedCourse, related_name="copies", on_delete=models.SET_NULL, null=True)
    version = models.PositiveIntegerField()
    request_key = models.UUIDField()
    fingerprint = models.CharField(max_length=64)

    class Meta:
        db_table = "course_copy"
        constraints = [models.UniqueConstraint(fields=["user", "request_key"], name="course_copy_request")]


class Follow(models.Model):
    follower = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="outgoing_follows", on_delete=models.CASCADE)
    following = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="incoming_follows", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "follow"
        constraints = [
            models.UniqueConstraint(fields=["follower", "following"], name="unique_follow"),
            models.CheckConstraint(condition=~models.Q(follower=models.F("following")), name="no_self_follow"),
        ]


class PostLike(models.Model):
    post = models.ForeignKey(Post, related_name="likes", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "post_like"
        constraints = [models.UniqueConstraint(fields=["post", "user"], name="unique_post_like")]


class Challenge(models.Model):
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    title = models.CharField(max_length=150)
    description = models.TextField()
    start_date = models.DateField()
    end_date = models.DateField()
    timezone = models.CharField(max_length=64, default="Asia/Seoul", validators=[validate_timezone])
    goal_type = models.CharField(max_length=24, choices=[("DISTINCT_VISITS", "서로 다른 관광지 방문")],
                                 default="DISTINCT_VISITS")
    target_count = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    country = models.ForeignKey("destinations.Country", null=True, blank=True, on_delete=models.PROTECT,
                                db_column="country_code")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "challenge"
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(start_date__lte=models.F("end_date")), name="challenge_dates"),
            models.CheckConstraint(condition=models.Q(target_count__gt=0), name="challenge_goal_positive"),
        ]


class ChallengeParticipation(models.Model):
    challenge = models.ForeignKey(Challenge, related_name="participations", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "challenge_participation"
        constraints = [models.UniqueConstraint(fields=["challenge", "user"], name="unique_challenge_member")]
