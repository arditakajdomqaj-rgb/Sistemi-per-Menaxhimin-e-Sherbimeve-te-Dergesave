from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from rest_framework import serializers

from config.validators import validate_phone_number

from .models import User


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()

    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False
    )

    def validate(self, attrs):
        # Krahason password-in me hash-in ne databaze
        user = authenticate(
            username=attrs["username"],
            password=attrs["password"]
        )

        if user is None:
            raise serializers.ValidationError(
                "INVALID_CREDENTIALS"
            )

        attrs["user"] = user
        return attrs


class UserSerializer(serializers.ModelSerializer):
    """Te dhenat e perdoruesit pa password."""

    phone = serializers.CharField(
        max_length=20,
        required=False,
        allow_blank=True,
        validators=[validate_phone_number]
    )

    class Meta:
        model = User

        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "role",
            "is_active"
        ]

        read_only_fields = ["id", "role"]


class CourierCreateSerializer(serializers.ModelSerializer):
    """Krijimi i nje korrieri nga admini."""

    password = serializers.CharField(
        write_only=True,
        min_length=8,
        trim_whitespace=False
    )

    phone = serializers.CharField(
        max_length=20,
        required=False,
        allow_blank=True,
        validators=[validate_phone_number]
    )

    class Meta:
        model = User

        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "password"
        ]

        extra_kwargs = {
            "first_name": {"required": True},
            "last_name": {"required": True}
        }

    def validate(self, attrs):
        # Krijon nje perdorues perkohesisht per validim
        user = User(
            username=attrs.get("username", ""),
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
            email=attrs.get("email", ""),
            phone=attrs.get("phone", ""),
            role=User.Role.COURIER
        )

        # Aplikon validatoret e password-it te Django-s
        try:
            validate_password(attrs["password"], user=user)

        except ValidationError as error:
            raise serializers.ValidationError({
                "password": error.messages
            })

        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")

        user = User(
            **validated_data,
            role=User.Role.COURIER
        )

        # Password-i ruhet i hash-uar
        user.set_password(password)
        user.save()

        return user