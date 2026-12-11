from collections.abc import Mapping

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.exceptions import APIException

from common.enums import Mode
from destinations.catalog import CATEGORIES
from destinations.models import Country, Currency

from .models import TravelProfile

User = get_user_model()
USERNAME_TAKEN = "이미 사용 중인 아이디예요."


class SignupSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    class Meta:
        model = User
        fields = ("id", "username", "nickname", "email", "password")
        read_only_fields = ("id",)
        extra_kwargs = {
            "username": {"validators": []},
            "email": {"write_only": True},
        }

    def validate_username(self, value):
        username = User.normalize_username(value)
        try:
            User._meta.get_field("username").run_validators(username)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

        if User.objects.filter(username=username).exists():
            raise serializers.ValidationError(USERNAME_TAKEN, code="unique")
        return username

    def validate(self, attrs):
        user = User(username=attrs["username"], nickname=attrs["nickname"], email=attrs.get("email", ""))
        try:
            validate_password(attrs["password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)
        except IntegrityError as exc:
            # The username can be taken between validation and the INSERT.
            if User.objects.filter(username=validated_data["username"]).exists():
                raise serializers.ValidationError({"username": [USERNAME_TAKEN]}, code="unique") from exc
            raise


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=User._meta.get_field("username").max_length)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_username(self, value):
        return User.normalize_username(value)


class RejectDisallowedFieldsMixin:
    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            writable_fields = {name for name, field in self.fields.items() if not field.read_only}
            disallowed_fields = sorted(data.keys() - writable_fields)
            if disallowed_fields:
                raise serializers.ValidationError(
                    {name: ["수정할 수 없는 항목이에요."] for name in disallowed_fields}
                )
        return super().to_internal_value(data)


class MyAccountSerializer(RejectDisallowedFieldsMixin, serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "nickname", "email")
        read_only_fields = ("id", "username")

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=validated_data.keys())
        return instance


class TravelProfileDefaultsUnavailable(APIException):
    status_code = 503
    default_code = "service_unavailable"


class TravelProfileSerializer(RejectDisallowedFieldsMixin, serializers.ModelSerializer):
    departure_country_code = serializers.PrimaryKeyRelatedField(
        source="departure_country",
        queryset=Country.objects.filter(is_enabled=True),
        allow_null=True,
        required=False,
    )
    base_currency_code = serializers.PrimaryKeyRelatedField(
        source="base_currency",
        queryset=Currency.objects.filter(is_active=True),
        required=False,
    )
    preferred_categories = serializers.ListField(
        child=serializers.ChoiceField(choices=CATEGORIES), required=False,
    )
    preferred_modes = serializers.ListField(
        child=serializers.ChoiceField(choices=[mode.value for mode in Mode]), required=False,
    )

    class Meta:
        model = TravelProfile
        fields = (
            "preferred_categories",
            "preferred_modes",
            "priority",
            "departure_country_code",
            "base_currency_code",
            "default_budget",
            "fuel_efficiency_km_per_l",
            "fuel_type",
        )

    def validate_preferred_categories(self, values):
        return list(dict.fromkeys(values))

    def validate_preferred_modes(self, values):
        return list(dict.fromkeys(values))

    def update(self, instance, validated_data):
        if not validated_data:
            return instance

        if instance.pk is None:
            if "base_currency" not in validated_data and not Currency.objects.filter(
                pk=instance.base_currency_id, is_active=True
            ).exists():
                raise TravelProfileDefaultsUnavailable()

            instance, created = TravelProfile.objects.get_or_create(
                user_id=instance.user_id,
                defaults=validated_data,
            )
            if created:
                return instance

        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=[*validated_data, "updated_at"])
        instance.refresh_from_db()
        return instance


class DeactivationSerializer(RejectDisallowedFieldsMixin, serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm = serializers.JSONField(write_only=True)

    def validate_confirm(self, value):
        if value is not True:
            raise serializers.ValidationError("회원 탈퇴를 확인해 주세요.")
        return value
