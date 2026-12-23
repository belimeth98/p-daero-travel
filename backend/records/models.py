from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from destinations.models import City, Currency, Destination
from destinations.validators import validate_timezone
from transport.models import RouteSegment
from trips.models import Itinerary, Trip


class Record(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="%(class)ss")
    itinerary = models.ForeignKey(Itinerary, on_delete=models.SET_NULL, null=True, blank=True)
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class VisitRecord(Record):
    city = models.ForeignKey(City, on_delete=models.PROTECT)
    destination = models.ForeignKey(Destination, on_delete=models.PROTECT, null=True, blank=True)
    place_label = models.CharField(max_length=200)
    visited_at = models.DateTimeField(null=True, blank=True)
    timezone = models.CharField(max_length=64, validators=[validate_timezone])

    class Meta:
        db_table = "visit_record"
        ordering = ["-visited_at", "-id"]
        indexes = [models.Index(fields=["trip", "visited_at"]), models.Index(fields=["destination", "visited_at"])]


class Expense(Record):
    class Category(models.TextChoices):
        TRANSPORT = "TRANSPORT", "교통비"
        LODGING = "LODGING", "숙박"
        FOOD = "FOOD", "식비"
        ACTIVITY = "ACTIVITY", "관광·체험"
        SHOPPING = "SHOPPING", "쇼핑"
        OTHER = "OTHER", "기타"

    label = models.CharField(max_length=150)
    category = models.CharField(max_length=12, choices=Category.choices)
    spent_on = models.DateField()
    amount = models.DecimalField(max_digits=18, decimal_places=4, validators=[MinValueValidator(Decimal(0))])
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT, db_column="currency_code")
    base_currency = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="+", db_column="base_currency_code")
    exchange_rate = models.DecimalField(max_digits=28, decimal_places=12, null=True, blank=True)
    converted_amount = models.DecimalField(max_digits=22, decimal_places=4, null=True, blank=True)
    rate_date = models.DateField(null=True, blank=True)
    rate_source = models.CharField(max_length=40, null=True, blank=True)
    # Set for the expense made from a typed transport fare; it goes away with that selection.
    route_segment = models.OneToOneField(RouteSegment, on_delete=models.CASCADE, null=True, blank=True,
                                         related_name="expense")

    class Meta:
        db_table = "expense"
        ordering = ["-spent_on", "-id"]
        indexes = [models.Index(fields=["trip", "spent_on"]), models.Index(fields=["trip", "category"])]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gte=0), name="expense_nonnegative"),
            models.CheckConstraint(condition=(
                Q(exchange_rate__isnull=True, converted_amount__isnull=True, rate_date__isnull=True, rate_source__isnull=True)
                | Q(exchange_rate__isnull=False, exchange_rate__gt=0, converted_amount__isnull=False,
                    converted_amount__gte=0, rate_date__isnull=False, rate_source__isnull=False)
            ), name="expense_rate_snapshot"),
        ]


class ChecklistItem(models.Model):
    trip = models.ForeignKey(Trip, related_name="checklist", on_delete=models.CASCADE)
    label = models.CharField(max_length=150)
    normalized = models.CharField(max_length=500, editable=False)
    is_done = models.BooleanField(default=False)
    source = models.CharField(max_length=10, default="MANUAL")
    sort_order = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "checklist_item"
        ordering = ["sort_order", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["trip", "normalized"], name="unique_checklist_label"),
            models.CheckConstraint(condition=Q(sort_order__gt=0), name="positive_checklist_order"),
        ]

    @staticmethod
    def key(label):
        return " ".join(label.split()).casefold()

    def save(self, *args, **kwargs):
        self.normalized = self.key(self.label)
        super().save(*args, **kwargs)
