from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q

from common.enums import Mode, SupportStatus
from .validators import validate_timezone


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Currency(TimestampedModel):
    code = models.CharField(primary_key=True, max_length=3,
                            validators=[RegexValidator(r"\A[A-Z]{3}\Z")])
    name = models.CharField(max_length=50)
    minor_units = models.SmallIntegerField(validators=[MinValueValidator(0), MaxValueValidator(4)])
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "currency"
        ordering = ["code"]
        constraints = [models.CheckConstraint(
            condition=Q(minor_units__gte=0, minor_units__lte=4), name="currency_minor_units_range")]

    def __str__(self):
        return self.code


class Country(TimestampedModel):
    code = models.CharField(primary_key=True, max_length=2,
                            validators=[RegexValidator(r"\A[A-Z]{2}\Z")])
    name_ko = models.CharField(max_length=80)
    default_currency = models.ForeignKey(
        Currency, on_delete=models.PROTECT, db_column="default_currency_code", related_name="countries")
    is_enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "country"
        ordering = ["code"]

    def __str__(self):
        return self.name_ko


class CityManager(models.Manager):
    def get_by_natural_key(self, country_code, city_key):
        return self.get(country_id=country_code, city_key=city_key)


class City(TimestampedModel):
    objects = CityManager()

    def natural_key(self):
        return self.country_id, self.city_key

    country = models.ForeignKey(
        Country, on_delete=models.PROTECT, db_column="country_code", related_name="cities")
    city_key = models.CharField(max_length=100)
    name_ko = models.CharField(max_length=120)
    name_local = models.CharField(max_length=160, null=True, blank=True)
    admin_area = models.CharField(max_length=120, null=True, blank=True)
    timezone = models.CharField(max_length=64, validators=[validate_timezone])
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True,
                                  validators=[MinValueValidator(-90), MaxValueValidator(90)])
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True,
                                   validators=[MinValueValidator(-180), MaxValueValidator(180)])
    is_enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "city"
        ordering = ["name_ko", "id"]
        constraints = [
            models.UniqueConstraint(fields=["country", "city_key"], name="city_country_key_unique"),
            models.CheckConstraint(
                condition=(Q(latitude__isnull=True, longitude__isnull=True)
                           | Q(latitude__isnull=False, longitude__isnull=False)),
                name="city_coordinates_pair"),
            models.CheckConstraint(condition=Q(latitude__isnull=True) | Q(latitude__gte=-90, latitude__lte=90),
                                   name="city_latitude_range"),
            models.CheckConstraint(condition=Q(longitude__isnull=True) | Q(longitude__gte=-180, longitude__lte=180),
                                   name="city_longitude_range"),
        ]

    def __str__(self):
        return f"{self.name_ko} ({self.country_id})"


class CityServiceSupport(TimestampedModel):
    # This is a capability type, NOT the DTO's transport ServiceType.
    class ServiceType(models.TextChoices):
        PLACE_SEARCH = "PLACE_SEARCH", "장소 검색"
        ROUTE = "ROUTE", "경로"
        MAP = "MAP", "지도"

    MODE_CHOICES = [("NA", "해당 없음"), *[(item.value, item.value) for item in Mode]]
    city = models.ForeignKey(City, on_delete=models.CASCADE, related_name="service_supports")
    provider = models.CharField(max_length=40)
    service_type = models.CharField(max_length=20, choices=ServiceType.choices)
    transport_mode = models.CharField(max_length=20, choices=MODE_CHOICES, default="NA")
    status = models.CharField(max_length=20, default=SupportStatus.UNVERIFIED.value,
                             choices=[(item.value, item.value) for item in SupportStatus])
    verified_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=300, null=True, blank=True)

    class Meta:
        db_table = "city_service_support"
        ordering = ["provider", "service_type", "transport_mode", "id"]
        constraints = [
            models.UniqueConstraint(fields=["city", "provider", "service_type", "transport_mode"],
                                    name="city_service_support_unique"),
            models.CheckConstraint(condition=Q(service_type__in=["PLACE_SEARCH", "ROUTE", "MAP"]),
                                   name="city_service_type_valid"),
            models.CheckConstraint(condition=Q(transport_mode__in=["NA", *[item.value for item in Mode]]),
                                   name="city_service_mode_valid"),
            models.CheckConstraint(condition=Q(status__in=[item.value for item in SupportStatus]),
                                   name="city_service_status_valid"),
            models.CheckConstraint(
                condition=(Q(service_type="ROUTE") & ~Q(transport_mode="NA"))
                          | Q(service_type__in=["PLACE_SEARCH", "MAP"], transport_mode="NA"),
                name="city_service_mode_matches"),
        ]


class DestinationManager(models.Manager):
    def get_by_natural_key(self, provider, external_id):
        return self.get(provider=provider, external_id=external_id)


class Destination(TimestampedModel):
    provider = models.CharField(max_length=40)
    external_id = models.CharField(max_length=255)
    city = models.ForeignKey(City, null=True, blank=True, on_delete=models.PROTECT,
                             related_name="destinations")
    name = models.CharField(max_length=200, null=True, blank=True)
    name_local = models.CharField(max_length=200, null=True, blank=True)
    category_code = models.CharField(max_length=40, null=True, blank=True)
    address = models.CharField(max_length=500, null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True,
                                  validators=[MinValueValidator(-90), MaxValueValidator(90)])
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True,
                                   validators=[MinValueValidator(-180), MaxValueValidator(180)])
    # Published textual fees are not guaranteed per-person amounts or budget estimates.
    price_info = models.TextField(blank=True, default="", max_length=2000)
    menu_info = models.TextField(blank=True, default="", max_length=2000)
    price_source_url = models.URLField(blank=True, default="", max_length=500)
    price_checked_at = models.DateTimeField(null=True, blank=True)
    details_provider = models.CharField(max_length=40, blank=True, default="")
    website_url = models.URLField(blank=True, default="", max_length=500)
    fetched_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    objects = DestinationManager()

    def natural_key(self):
        return self.provider, self.external_id

    class Meta:
        db_table = "destination"
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["provider", "external_id"], name="destination_source_unique"),
            models.CheckConstraint(
                condition=Q(latitude__isnull=True, longitude__isnull=True)
                          | Q(latitude__isnull=False, longitude__isnull=False),
                name="destination_coordinates_pair"),
            models.CheckConstraint(condition=Q(latitude__isnull=True) | Q(latitude__gte=-90, latitude__lte=90),
                                   name="destination_latitude_range"),
            models.CheckConstraint(condition=Q(longitude__isnull=True) | Q(longitude__gte=-180, longitude__lte=180),
                                   name="destination_longitude_range"),
        ]


class Favorite(TimestampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites")
    destination = models.ForeignKey(Destination, on_delete=models.PROTECT, related_name="favorites")

    class Meta:
        db_table = "favorite"
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "destination"], name="favorite_user_place_unique")]


class DestinationContentManager(models.Manager):
    def get_by_natural_key(self, provider, external_id):
        return self.get(destination__provider=provider, destination__external_id=external_id)


class DestinationContent(TimestampedModel):
    destination = models.OneToOneField(Destination, on_delete=models.CASCADE,
                                       related_name="content")
    provider = models.CharField(max_length=40, default="TOURAPI")
    source_external_id = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="", max_length=20000)
    description_source_url = models.URLField(max_length=500, blank=True, default="")
    description_checked_at = models.DateTimeField(null=True, blank=True)
    image_url = models.URLField(max_length=1000, blank=True, default="")
    image_title = models.CharField(max_length=200, blank=True, default="")
    image_credit = models.CharField(max_length=300, blank=True, default="")
    image_license_code = models.CharField(max_length=20, blank=True, default="")
    image_source_url = models.URLField(max_length=1000, blank=True, default="")
    image_checked_at = models.DateTimeField(null=True, blank=True)
    objects = DestinationContentManager()

    def natural_key(self):
        return self.destination.natural_key()

    natural_key.dependencies = ["destinations.destination"]

    def clean(self):
        from django.core.exceptions import ValidationError
        from . import wikimedia
        from .content import LICENSES, SOURCE_URL, image_url
        identifier = self.source_external_id
        if self.provider == "TOURAPI" and identifier.isdigit():
            description_ok = self.description_source_url == SOURCE_URL
            image_ok = (image_url(self.image_url) == self.image_url and self.image_license_code in LICENSES
                        and self.image_source_url == self.image_url)
        elif self.provider == wikimedia.PROVIDER and identifier.startswith("Q") and identifier[1:].isdigit():
            description_ok = self.description_source_url.startswith(wikimedia.WIKIPEDIA_PAGE)
            image_ok = (wikimedia.image_url(self.image_url) == self.image_url
                        and self.image_license_code in wikimedia.LICENSES
                        and self.image_source_url.startswith(wikimedia.COMMONS_PAGE))
        else:
            raise ValidationError("허용한 콘텐츠 참조를 사용하세요.")
        if self.description and not description_ok:
            raise ValidationError("소개문 출처를 확인하세요.")
        if self.image_url and (not image_ok or not self.image_credit):
            raise ValidationError("사진 URL·출처·이용조건을 확인하세요.")

    class Meta:
        db_table = "destination_content"
        ordering = ["destination_id"]
