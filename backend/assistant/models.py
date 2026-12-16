from django.conf import settings
from django.db import models
from django.db.models import Q


class ChatSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_sessions")
    trip = models.ForeignKey("trips.Trip", on_delete=models.SET_NULL, related_name="chat_sessions",
                             null=True, blank=True)
    title = models.CharField(max_length=150, null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "chat_session"
        ordering = ["-updated_at", "-id"]
        indexes = [models.Index(fields=["user", "-updated_at", "-id"], name="chat_session_user_recent_idx")]


class ChatMessage(models.Model):
    class Role(models.TextChoices):
        USER = "USER", "사용자"
        ASSISTANT = "ASSISTANT", "어시스턴트"

    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=9, choices=Role.choices)
    content = models.TextField()
    sequence = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "chat_message"
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(fields=["session", "sequence"], name="chat_message_unique_sequence"),
            models.CheckConstraint(condition=Q(sequence__gt=0), name="chat_message_positive_sequence"),
            models.CheckConstraint(condition=Q(role__in=["USER", "ASSISTANT"]), name="chat_message_valid_role"),
        ]
