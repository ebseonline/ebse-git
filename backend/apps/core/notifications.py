"""Short notification emails for marketplace events (new quotation, quotation accepted…).

Sent after the database transaction commits, through the configured email backend (console on
dev/staging). A delivery problem is logged and never breaks the action that triggered it.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def notify(user, *, subject, lines, path):
    """Email `user` a few plain-text lines and a link to `path` in the web app."""
    if not user.email or not user.is_active:
        return
    body = render_to_string(
        "core/notification.txt",
        {"user": user, "lines": lines, "link": f"{settings.FRONTEND_URL}{path}"},
    )

    def send():
        try:
            EmailMessage(subject=f"EBSE: {subject}", body=body, to=[user.email]).send()
        except Exception:
            logger.exception("Failed to send notification %r to user %s", subject, user.pk)

    transaction.on_commit(send)
