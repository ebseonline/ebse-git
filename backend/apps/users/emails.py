import logging
from urllib.parse import urlencode

from django.conf import settings

from apps.core.emailing import send_templated_email

logger = logging.getLogger(__name__)


def frontend_link(path, **params):
    return f"{settings.FRONTEND_URL}{path}?{urlencode(params)}"


def _send(user, subject, template, context):
    try:
        send_templated_email(user.email, subject, template, {"user": user, **context})
    except Exception:
        # Delivery problems must not break registration/reset; the user can request another email.
        logger.exception("Failed to send %s email to user %s", template, user.pk)


def send_verification_email(user, token):
    _send(
        user,
        "Confirm your EBSE email address",
        "users/emails/verify_email",
        {
            "link": frontend_link("/verify-email", token=token),
            "valid_days": max(1, settings.EMAIL_VERIFICATION_TIMEOUT // 86400),
        },
    )


def send_password_reset_email(user, uid, token):
    _send(
        user,
        "Reset your EBSE password",
        "users/emails/password_reset",
        {
            "link": frontend_link("/reset-password", uid=uid, token=token),
            "valid_minutes": max(1, settings.PASSWORD_RESET_TIMEOUT // 60),
        },
    )
