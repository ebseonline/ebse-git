"""Signed, expiring email verification tokens (no database table).

The token embeds the email address, so it stops working if the user's email changes.
"""

from django.conf import settings
from django.core import signing

EMAIL_VERIFICATION_SALT = "users.email-verification"


class InvalidVerificationToken(Exception):
    pass


class ExpiredVerificationToken(InvalidVerificationToken):
    pass


def make_email_verification_token(user):
    return signing.dumps(
        {"uid": str(user.pk), "email": user.email},
        salt=EMAIL_VERIFICATION_SALT,
        compress=True,
    )


def read_email_verification_token(token):
    """Returns {"uid": ..., "email": ...} or raises InvalidVerificationToken."""
    try:
        return signing.loads(
            token,
            salt=EMAIL_VERIFICATION_SALT,
            max_age=settings.EMAIL_VERIFICATION_TIMEOUT,
        )
    except signing.SignatureExpired as exc:
        raise ExpiredVerificationToken from exc
    except signing.BadSignature as exc:
        raise InvalidVerificationToken from exc
