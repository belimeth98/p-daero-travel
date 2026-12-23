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


class Itinerary(models.Model):
    class Kind(models.TextChoices):
        VISIT = "VISIT", "방문"
        ACTIVITY = "ACTIVITY", "활동"
        MOVE = "MOVE", "이동"
        FLIGHT = "FLIGHT", "항공"

    class Status(models.TextChoices):
        PLANNED = "PLANNED", "방문 예정"
        VISITED = "VISITED", "방문 완료"
        CANCELLED = "CANCELLED", "취소"

    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="itineraries")
    trip_city = models.ForeignKey(TripCity, on_delete=models.RESTRICT, null=True, blank=True,
                                  related_name="itineraries")
    city = models.ForeignKey("destinations.City", on_delete=models.PROTECT, related_name="itineraries")
    destination = models.ForeignKey("destinations.Destination", on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="itineraries")
    google_place_id = models.CharField(max_length=255, null=True, blank=True)
    kakao_place_id = models.CharField(max_length=32, null=True, blank=True)
    kakao_place_url = models.URLField(max_length=200, null=True, blank=True)
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.VISIT)
    day_index = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    end_day_index = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    sort_order = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    local_start_time = models.TimeField(null=True, blank=True)
    local_end_time = models.TimeField(null=True, blank=True)
    start_timezone = models.CharField(max_length=64)
    end_timezone = models.CharField(max_length=64)
    start_utc_offset_minutes = models.SmallIntegerField(null=True, blank=True)
    end_utc_offset_minutes = models.SmallIntegerField(null=True, blank=True)
    start_at = models.DateTimeField(null=True, blank=True)
    end_at = models.DateTimeField(null=True, blank=True)
    is_fixed = models.BooleanField(default=False)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.PLANNED)
    private_note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "itinerary"
        ordering = ["day_index", "sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["trip", "day_index", "sort_order"], name="itinerary_unique_day_order"),
            models.CheckConstraint(condition=Q(day_index__gt=0, end_day_index__gt=0, sort_order__gt=0),
                                   name="itinerary_positive_order"),
            models.CheckConstraint(
                condition=(Q(start_at__isnull=True, end_at__isnull=True)
                           | Q(start_at__isnull=False, end_at__isnull=False, end_at__gte=models.F("start_at"))),
                name="itinerary_utc_pair_in_order",
            ),
        ]


class FlightSchedule(models.Model):
    itinerary = models.OneToOneField(Itinerary, on_delete=models.CASCADE, related_name="flight")
    arrival_city = models.ForeignKey("destinations.City", on_delete=models.PROTECT, related_name="flight_arrivals")
    departure_airport = models.CharField(max_length=150)
    arrival_airport = models.CharField(max_length=150)
    flight_number = models.CharField(max_length=20, null=True, blank=True)
    estimated_amount = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True,
                                           validators=[MinValueValidator(Decimal("0"))])
    currency = models.ForeignKey("destinations.Currency", on_delete=models.PROTECT, null=True, blank=True,
                                 db_column="currency_code")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "flight_schedule"
        constraints = [
            models.CheckConstraint(
                condition=Q(estimated_amount__isnull=True) | Q(estimated_amount__gte=0, currency__isnull=False),
                name="flight_amount_nonnegative_with_currency",
            ),
        ]
