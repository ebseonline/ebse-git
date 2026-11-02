from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import RegexValidator
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed

from apps.core.permissions import get_creator_profile

from .models import normalize_email_address, normalize_username

User = get_user_model()

phone_validator = RegexValidator(
    regex=r"^\+?[0-9]{7,15}$",
    message="Enter a valid phone number (digits only, optional leading +).",
)

INVALID_CREDENTIALS = "Invalid username/email or password."


class UserSerializer(serializers.ModelSerializer):
    """The logged-in user's own account, including their creator role summary."""

    is_creator = serializers.SerializerMethodField()
    creator_status = serializers.SerializerMethodField()
    creator_slug = serializers.SerializerMethodField()
    is_verified_creator = serializers.SerializerMethodField()
    phone = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=20,
        validators=[phone_validator],
    )

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "phone",
            "is_email_verified",
            "is_phone_verified",
            "date_joined",
            "is_creator",
            "creator_status",
            "creator_slug",
            "is_verified_creator",
        ]
        read_only_fields = [
            "id",
            "username",
            "email",
            "is_email_verified",
            "is_phone_verified",
            "date_joined",
        ]
        extra_kwargs = {
            "first_name": {"allow_blank": False, "max_length": 150},
            "last_name": {"allow_blank": False, "max_length": 150},
        }

    def get_is_creator(self, user) -> bool:
        return get_creator_profile(user) is not None

    def get_creator_status(self, user) -> str | None:
        profile = get_creator_profile(user)
        return profile.approval_status if profile else None

    def get_creator_slug(self, user) -> str | None:
        profile = get_creator_profile(user)
        return profile.slug if profile else None

    def get_is_verified_creator(self, user) -> bool:
        profile = get_creator_profile(user)
        return bool(profile and profile.is_verified)

    def validate_phone(self, value):
        return value or None


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, style={"input_type": "password"})
    phone = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=20,
        validators=[phone_validator],
    )

    class Meta:
        model = User
        fields = ["username", "email", "password", "first_name", "last_name", "phone"]
        extra_kwargs = {
            "first_name": {"required": True, "allow_blank": False},
            "last_name": {"required": True, "allow_blank": False},
            "email": {"required": True, "allow_blank": False},
        }

    def validate_username(self, value):
        value = normalize_username(value)
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("A user with that username already exists.")
        return value

    def validate_email(self, value):
        value = normalize_email_address(value)
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with that email already exists.")
        return value

    def validate(self, attrs):
        candidate = User(
            username=attrs.get("username"),
            email=attrs.get("email"),
            first_name=attrs.get("first_name"),
            last_name=attrs.get("last_name"),
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(help_text="Username or email address.")
    password = serializers.CharField(trim_whitespace=False, style={"input_type": "password"})

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            identifier=attrs["identifier"],
            password=attrs["password"],
        )
        if user is None:
            raise AuthenticationFailed(INVALID_CREDENTIALS, code="invalid_credentials")
        attrs["user"] = user
        return attrs


class RefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)


class AuthResponseSerializer(TokenPairSerializer):
    user = UserSerializer(read_only=True)


class EmailVerifySerializer(serializers.Serializer):
    token = serializers.CharField()


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(trim_whitespace=False, style={"input_type": "password"})


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False, style={"input_type": "password"})
    new_password = serializers.CharField(trim_whitespace=False, style={"input_type": "password"})

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Your current password is incorrect.")
        return value

    def validate_new_password(self, value):
        validate_new_password(value, self.context["request"].user)
        return value


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()


def validate_new_password(password, user):
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))
