from collections.abc import Mapping
from io import BytesIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.urls import reverse
from PIL import Image, ImageOps
from rest_framework import serializers
from rest_framework.exceptions import APIException

from common.enums import Mode
from destinations.catalog import CATEGORIES
from destinations.models import Country, Currency

from .models import TravelProfile

User = get_user_model()
USERNAME_TAKEN = "이미 사용 중인 아이디예요."
NICKNAME_TAKEN = "이미 사용 중인 닉네임이에요."


def ensure_nickname_free(nickname, user=None):
    """Case-insensitive, and deactivated accounts keep their name. Accounts that already share one keep it."""
    others = User.objects.filter(nickname__iexact=nickname)
    if user is not None:
        if nickname == user.nickname:
            return nickname
        others = others.exclude(pk=user.pk)
    if others.exists():
        raise serializers.ValidationError(NICKNAME_TAKEN, code="unique")
    return nickname


def ensure_username_free(value):
    username = User.normalize_username(value)
    try:
        User._meta.get_field("username").run_validators(username)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(exc.messages) from exc

    if User.objects.filter(username=username).exists():
        raise serializers.ValidationError(USERNAME_TAKEN, code="unique")
    return username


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
        return ensure_username_free(value)

    def validate_nickname(self, value):
        return ensure_nickname_free(value)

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


class NicknameCheckSerializer(serializers.Serializer):
    nickname = serializers.CharField(max_length=User._meta.get_field("nickname").max_length)


class UsernameCheckSerializer(serializers.Serializer):
    username = serializers.CharField()

    def validate_username(self, value):
        """A taken name is an answer, not an input error; a malformed one is still rejected."""
        try:
            ensure_username_free(value)
        except serializers.ValidationError as exc:
            if exc.get_codes() != ["unique"]:
                raise
            self.available = False
        else:
            self.available = True
        return value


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
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "username", "nickname", "email", "avatar_url")
        read_only_fields = ("id", "username")

    def get_avatar_url(self, user):
        if not user.avatar:
            return None
        version = Path(user.avatar.name).stem
        return f"{reverse('accounts:avatar')}?v={version}"

    def validate_nickname(self, value):
        return ensure_nickname_free(value, self.instance)

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=validated_data.keys())
        return instance


class TravelProfileDefaultsUnavailable(APIException):
    status_code = 503
    default_code = "service_unavailable"


class PriorityField(serializers.ChoiceField):
    # COST is no longer offered; rows saved with it read as BALANCED.
    def __init__(self, **kwargs):
        choices = [choice for choice in TravelProfile.Priority.choices if choice[0] != TravelProfile.Priority.COST]
        super().__init__(choices=choices, required=False, **kwargs)

    def to_representation(self, value):
        return TravelProfile.Priority.BALANCED if value == TravelProfile.Priority.COST else value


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
    priority = PriorityField()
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


class PasswordChangeSerializer(RejectDisallowedFieldsMixin, serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["new_password"] == attrs["current_password"]:
            raise serializers.ValidationError({"new_password": ["현재 비밀번호와 다른 비밀번호를 입력해 주세요."]})
        try:
            validate_password(attrs["new_password"], user=self.context["user"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": exc.messages}) from exc
        return attrs


class AvatarUploadSerializer(RejectDisallowedFieldsMixin, serializers.Serializer):
    avatar = serializers.FileField(write_only=True)

    def validate_avatar(self, upload):
        if upload.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("프로필 사진은 5 MiB 이하여야 해요.")

        try:
            with Image.open(upload, formats=("JPEG", "PNG", "WEBP")) as source:
                if source.width * source.height > 16_000_000:
                    raise serializers.ValidationError("프로필 사진은 1,600만 픽셀 이하여야 해요.")
                if getattr(source, "is_animated", False):
                    raise serializers.ValidationError("움직이지 않는 사진을 선택해 주세요.")

                with ImageOps.exif_transpose(source) as oriented:
                    oriented.thumbnail((512, 512))
                    with oriented.convert("RGBA") as normalized, BytesIO() as output:
                        normalized.info.clear()
                        normalized.save(output, format="PNG")
                        return ContentFile(output.getvalue())
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise serializers.ValidationError("유효한 JPEG, PNG 또는 WebP 사진을 올려 주세요.") from None
