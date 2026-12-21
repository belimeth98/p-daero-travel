from django.conf import settings
from django.db import models
from django.db.models import Q


class ChatSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_sessions")
    trip = models.ForeignKey("trips.Trip", on_delete=models.SET_NULL, related_name="chat_sessions",
                             null=True, blank=True)
    title = models.CharField(max_length=150, null=True, blank=True)
    # Confirmed scheduling conditions for trip consultations; a chat transcript is never a proposal input.
    conditions = models.JSONField(default=dict, blank=True)
    conditions_revision = models.PositiveBigIntegerField(default=0)
    last_proposal = models.ForeignKey("assistant.AIProposal", on_delete=models.SET_NULL, related_name="+",
                                      null=True, blank=True)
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


class AIProposal(models.Model):
    class RequestType(models.TextChoices):
        GENERATE = "GENERATE"
        REPLAN = "REPLAN"
        PERSONALIZE = "PERSONALIZE"

    class Status(models.TextChoices):
        VALIDATED = "VALIDATED"
        REJECTED = "REJECTED"
        APPROVED = "APPROVED"
        CANCELLED = "CANCELLED"
        EXPIRED = "EXPIRED"

    trip = models.ForeignKey("trips.Trip", on_delete=models.CASCADE, related_name="ai_proposals")
    request_type = models.CharField(max_length=11, choices=RequestType.choices)
    request_reason = models.CharField(max_length=500, blank=True)
    base_plan_version = models.PositiveBigIntegerField()
    constraints = models.JSONField(default=dict)
    candidates = models.JSONField(default=list)
    status = models.CharField(max_length=9, choices=Status.choices)
    selected_key = models.CharField(max_length=64, null=True, blank=True)
    expires_at = models.DateTimeField()
    approved_at = models.DateTimeField(null=True, blank=True)
    before_snapshot = models.JSONField(null=True, blank=True)
    after_snapshot = models.JSONField(null=True, blank=True)
    applied_plan_version = models.PositiveBigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ai_proposal"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["trip", "-created_at", "-id"], name="ai_proposal_trip_recent_idx"),
            models.Index(fields=["trip", "status", "-approved_at"], name="ai_proposal_history_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(base_plan_version__gt=0), name="ai_proposal_positive_version"),
            models.CheckConstraint(
                condition=~Q(status="APPROVED") | Q(selected_key__isnull=False, approved_at__isnull=False,
                                                  applied_plan_version__isnull=False, before_snapshot__isnull=False,
                                                  after_snapshot__isnull=False),
                name="ai_proposal_approval_fields",
            ),
        ]


class TripGuide(models.Model):
    """User-owned preparation answers, independent of the actual travel plan."""

    trip = models.OneToOneField("trips.Trip", on_delete=models.CASCADE, related_name="guide")
    purpose = models.CharField(max_length=8, default="GENERATE", choices=[("GENERATE", "여행 준비"), ("REPLAN", "남은 일정 조정")])
    step = models.PositiveSmallIntegerField(default=0)
    answers = models.JSONField(default=dict)
    skipped_steps = models.JSONField(default=list)
    paused = models.BooleanField(default=False)
    finished = models.BooleanField(default=False)
    revision = models.PositiveBigIntegerField(default=0)
    last_proposal = models.ForeignKey(AIProposal, null=True, blank=True, on_delete=models.SET_NULL, related_name="guides")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "trip_guide"
        constraints = [models.CheckConstraint(condition=Q(step__gte=0, step__lte=3), name="trip_guide_step_range")]
