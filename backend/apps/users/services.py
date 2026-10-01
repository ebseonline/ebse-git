"""Account business rules. Views and the admin call these; they hold no HTTP logic."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import update_last_login
from django.core.exceptions import ValidationError
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.exceptions import DomainError

from . import emails
from .tokens import (
    ExpiredVerificationToken,
    InvalidVerificationToken,
    make_email_verification_token,
    read_email_verification_token,
)

User = get_user_model()


# Tokens ---------------------------------------------------------------------------------------

def issue_tokens(user):
    """New refresh token (and its access token) for a user who just proved who they are."""
    if jwt_settings.UPDATE_LAST_LOGIN:
        update_last_login(None, user)
    return RefreshToken.for_user(user)


def revoke_all_refresh_tokens(user):
    """Blacklist every outstanding refresh token of the user (signs out all sessions)."""
    for token in OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True):
        BlacklistedToken.objects.get_or_create(token=token)


# Registration & email verification ------------------------------------------------------------

def register_user(*, username, email, password, first_name, last_name, phone=None):
    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
        phone=phone or None,
    )
    transaction.on_commit(lambda: send_verification_email(user))
    return user


def send_verification_email(user):
    if user.is_email_verified:
        return
    emails.send_verification_email(user, make_email_verification_token(user))


def verify_email(token):
    """Marks the user's email verified. Verifying an already verified email is harmless."""
    try:
        payload = read_email_verification_token(token)
    except ExpiredVerificationToken:
        raise DomainError(
            "This verification link has expired. Please request a new one.",
            code="token_expired",
        )
    except InvalidVerificationToken:
        raise DomainError("This verification link is invalid.", code="invalid_token")

    user = User.objects.filter(pk=payload.get("uid"), is_active=True).first()
    if user is None or user.email != payload.get("email"):
        raise DomainError("This verification link is invalid.", code="invalid_token")

    if not user.is_email_verified:
        user.is_email_verified = True
        user.save(update_fields=["is_email_verified"])
    return user


# Passwords ------------------------------------------------------------------------------------

def request_password_reset(email):
    """Sends a reset link if an active account has this email. Never reveals whether it exists."""
    user = User.objects.filter(email__iexact=(email or "").strip(), is_active=True).first()
    if user is None or not user.has_usable_password():
        return
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    emails.send_password_reset_email(user, uid, default_token_generator.make_token(user))


def get_user_for_password_reset(uid, token):
    """The user a reset link belongs to, or DomainError if the link is invalid/expired/used."""
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uid)), is_active=True)
    except (TypeError, ValueError, OverflowError, ValidationError, User.DoesNotExist):
        user = None
    if user is None or not default_token_generator.check_token(user, token):
        raise DomainError(
            "This password reset link is invalid or has expired. Please request a new one.",
            code="invalid_token",
        )
    return user


@transaction.atomic
def set_new_password(user, new_password):
    """Changes the password and signs the user out of every session."""
    user.set_password(new_password)
    user.save(update_fields=["password"])
    revoke_all_refresh_tokens(user)


def change_password(user, new_password):
    """Password change by a logged-in user: other sessions end, this one gets fresh tokens."""
    set_new_password(user, new_password)
    return issue_tokens(user)

