from collections.abc import Mapping

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers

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


class MyAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "nickname", "email")
        read_only_fields = ("id", "username")

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            writable_fields = {name for name, field in self.fields.items() if not field.read_only}
            disallowed_fields = sorted(data.keys() - writable_fields)
            if disallowed_fields:
                raise serializers.ValidationError(
                    {name: ["수정할 수 없는 항목이에요."] for name in disallowed_fields}
                )
        return super().to_internal_value(data)

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=validated_data.keys())
        return instance
