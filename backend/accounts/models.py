from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models

from common.enums import FuelType


class User(AbstractUser):
    nickname = models.CharField("닉네임", max_length=50)
    avatar = models.ImageField("프로필 사진", upload_to="avatars/", blank=True)

    REQUIRED_FIELDS = ["nickname"]


class TravelProfile(models.Model):
    class Priority(models.TextChoices):
        BALANCED = "BALANCED", "균형"
        TIME = "TIME", "시간"
        COST = "COST", "비용"
        COMFORT = "COMFORT", "편안함"

    DEFAULT_BASE_CURRENCY = "KRW"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="travel_profile",
    )
    departure_country = models.ForeignKey(
        "destinations.Country",
        on_delete=models.PROTECT,
        db_column="departure_country_code",
        null=True,
        blank=True,
    )
    base_currency = models.ForeignKey(
        "destinations.Currency",
        on_delete=models.PROTECT,
        db_column="base_currency_code",
        default=DEFAULT_BASE_CURRENCY,
    )
    preferred_categories = models.JSONField(default=list, blank=True)
    preferred_modes = models.JSONField(default=list, blank=True)
    default_budget = models.DecimalField(
        max_digits=18, decimal_places=4, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.BALANCED)
    fuel_efficiency_km_per_l = models.DecimalField(
        max_digits=8, decimal_places=3, default=Decimal("12"),
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    fuel_type = models.CharField(
        max_length=40,
        choices=[(kind.value, kind.value) for kind in FuelType],
        default=FuelType.GASOLINE.value,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "travel_profile"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(default_budget__isnull=True) | models.Q(default_budget__gte=0),
                name="travel_profile_budget_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(fuel_efficiency_km_per_l__gt=0),
                name="travel_profile_fuel_efficiency_positive",
            ),
        ]
