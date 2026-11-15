"""Short notification emails for marketplace events (new quotation, creator approved…).

Sent after the database transaction commits, through the configured mailer. A delivery problem
is logged and never breaks the action that triggered it.
"""

import logging

from django.conf import settings
from django.db import transaction

from apps.core.emailing import send_templated_email

logger = logging.getLogger(__name__)


def notify(user, *, subject, lines, path=None, action="Open EBSE"):
    """Email `user` a few lines and, if `path` is given, a button to that page of the web app."""
    if not user.email or not user.is_active:
        return
    context = {
        "user": user,
        "lines": lines,
        "link": f"{settings.FRONTEND_URL}{path}" if path is not None else "",
        "action": action,
    }

    def send():
        try:
            send_templated_email(user.email, f"EBSE: {subject}", "core/notification", context)
        except Exception:
            logger.exception("Failed to send notification %r to user %s", subject, user.pk)

    transaction.on_commit(send)
