"""One way to build EBSE emails: a plain-text body plus a branded HTML version.

`template` names a pair of templates without the extension: `<template>.txt` and `<template>.html`
(the HTML one usually extends `core/emails/base.html`). Delivery goes through the configured
mailer (see EMAIL_DELIVERY in settings). Errors are raised; callers decide whether to log them.
"""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string


def send_templated_email(to, subject, template, context):
    context = {"frontend_url": settings.FRONTEND_URL, "subject": subject, **context}
    message = EmailMultiAlternatives(
        subject=subject,
        body=render_to_string(f"{template}.txt", context),
        to=[to],
        reply_to=settings.EMAIL_REPLY_TO or None,
    )
    message.attach_alternative(render_to_string(f"{template}.html", context), "text/html")
    message.send()
