from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from common.enums import AmountStatus, CostBasis, Mode, SegmentStatus, ServiceType, TimeType


class RouteSegment(models.Model):
    from_itinerary = models.ForeignKey("trips.Itinerary", on_delete=models.CASCADE, related_name="outgoing_routes")
    to_itinerary = models.ForeignKey("trips.Itinerary", on_delete=models.CASCADE, related_name="incoming_routes")
    mode = models.CharField(max_length=12, choices=[(value.value, value.value) for value in Mode])
    transport_service_type = models.CharField(
        max_length=20, choices=[(value.value, value.value) for value in ServiceType], null=True, blank=True,
    )
    time_type = models.CharField(max_length=12, choices=[(value.value, value.value) for value in TimeType],
                                 default=TimeType.UNKNOWN)
    provider = models.CharField(max_length=40)
    external_ref = models.CharField(max_length=255, null=True, blank=True)
    schedule_snapshot = models.JSONField(null=True, blank=True)
    cost_components = models.JSONField(null=True, blank=True)
    fuel_estimate_inputs = models.JSONField(null=True, blank=True)
    distance_m = models.PositiveBigIntegerField(null=True, blank=True)
    duration_sec = models.PositiveBigIntegerField(null=True, blank=True)
    transfer_count = models.PositiveIntegerField(null=True, blank=True)
    includes_waiting = models.BooleanField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True, default="")
    amount = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    currency = models.ForeignKey("destinations.Currency", on_delete=models.PROTECT, db_column="currency_code",
                                 null=True, blank=True)
    cost_status = models.CharField(max_length=12, choices=[(value.value, value.value) for value in AmountStatus],
                                   default=AmountStatus.UNKNOWN)
    cost_basis = models.CharField(max_length=12, choices=[(value.value, value.value) for value in CostBasis],
                                  default=CostBasis.UNKNOWN)
    party_size_snapshot = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    fetched_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    query_fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=12, choices=[(value.value, value.value) for value in SegmentStatus],
                              default=SegmentStatus.UNVERIFIED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "route_segment"
        constraints = [
            models.UniqueConstraint(fields=["from_itinerary", "to_itinerary"], name="route_segment_unique_pair"),
            models.CheckConstraint(condition=~Q(from_itinerary=F("to_itinerary")), name="route_segment_distinct_pair"),
            models.CheckConstraint(condition=Q(party_size_snapshot__gt=0), name="route_segment_positive_party"),
            models.CheckConstraint(
                condition=Q(amount__isnull=True, cost_status="UNKNOWN") | (
                    Q(amount__isnull=False, amount__gte=0, currency__isnull=False) & ~Q(cost_status="UNKNOWN")
                ),
                name="route_segment_known_cost",
            ),
        ]
