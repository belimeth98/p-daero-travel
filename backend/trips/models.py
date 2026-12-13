from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from accounts.models import TravelProfile
from common.enums import FuelType


class Trip(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "초안"
        PLANNED = "PLANNED", "계획"
        IN_PROGRESS = "IN_PROGRESS", "진행 중"
        COMPLETED = "COMPLETED", "완료"
        CANCELLED = "CANCELLED", "취소"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="trips")
    title = models.CharField(max_length=150)
    departure_city = models.ForeignKey("destinations.City", on_delete=models.PROTECT, null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    duration_days = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    party_size = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    base_currency = models.ForeignKey("destinations.Currency", on_delete=models.PROTECT, db_column="base_currency_code")
    budget = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True,
                                 validators=[MinValueValidator(Decimal("0"))])
    budget_is_hard_limit = models.BooleanField(default=False)
    allowed_modes = models.JSONField(default=list, blank=True)
    priority = models.CharField(max_length=8, choices=TravelProfile.Priority.choices,
                                default=TravelProfile.Priority.BALANCED)
    fuel_efficiency_km_per_l = models.DecimalField(
        max_digits=8, decimal_places=3, default=Decimal("12"),
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    fuel_type = models.CharField(max_length=40, choices=[(fuel.value, fuel.value) for fuel in FuelType],
                                 default=FuelType.GASOLINE)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    plan_version = models.PositiveBigIntegerField(default=1)
    routes_need_recalculation = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "trip"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "-created_at", "-id"], name="trip_user_recent_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(duration_days__gt=0, party_size__gt=0, plan_version__gt=0),
                                   name="trip_positive_counts"),
            models.CheckConstraint(condition=Q(status="DRAFT") | Q(start_date__isnull=False),
                                   name="trip_date_unless_draft"),
            models.CheckConstraint(condition=Q(budget__gte=0) | Q(budget__isnull=True), name="trip_budget_nonnegative"),
            models.CheckConstraint(condition=Q(fuel_efficiency_km_per_l__gt=0), name="trip_positive_efficiency"),
        ]

    @property
    def end_date(self):
        if self.start_date is not None:
            return self.start_date + timedelta(days=self.duration_days - 1)
        return None


class TripCity(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="cities")
    city = models.ForeignKey("destinations.City", on_delete=models.PROTECT, related_name="trip_visits")
    visit_order = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "trip_city"
        ordering = ["visit_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["trip", "visit_order"], name="trip_city_unique_visit_order"),
            models.CheckConstraint(condition=Q(visit_order__gt=0), name="trip_city_positive_visit_order"),
        ]
