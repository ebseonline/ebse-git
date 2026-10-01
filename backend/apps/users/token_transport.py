"""How the refresh token travels between the API and the browser.

Views never read or write the refresh token directly; they go through this module.

Supported mode today: "body" — the refresh token is returned in, and read from, the JSON body.
Planned "cookie" mode (once EBSE has its own domain): `attach_refresh` sets an HttpOnly,
Secure, SameSite cookie scoped to the auth endpoints and removes it from the body;
`read_refresh` reads that cookie; `clear_refresh` deletes it. Only this module changes.
"""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

SUPPORTED_MODES = ("body",)


def _mode():
    mode = settings.AUTH_REFRESH_TRANSPORT
    if mode not in SUPPORTED_MODES:
        raise ImproperlyConfigured(f"Unsupported AUTH_REFRESH_TRANSPORT: {mode!r}")
    return mode


def attach_refresh(response, refresh):
    """Deliver a (new) refresh token to the client."""
    _mode()
    response.data["refresh"] = str(refresh)
    return response


def read_refresh(request):
    """The refresh token sent by the client, or None."""
    _mode()
    value = request.data.get("refresh")
    return value if isinstance(value, str) and value else None


def clear_refresh(response):
    """Remove the refresh token from the client (no-op in body mode)."""
    _mode()
    return response
