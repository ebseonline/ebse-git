import json
import urllib.error
import urllib.request
from email.utils import parseaddr

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends import console
from django.core.mail.backends.base import BaseEmailBackend


class ReadableConsoleEmailBackend(console.EmailBackend):
    """Development/staging email backend: prints emails to the log, body as written.

    Django's console backend prints the MIME-encoded message, where long lines such as
    verification links are quoted-printable encoded ("=3D", soft line breaks) and can't be
    copied from the log. This prints the plain-text body unencoded instead. Not for production.
    """

    def write_message(self, message):
        text = (
            f"Subject: {message.subject}\n"
            f"From: {message.from_email}\n"
            f"To: {', '.join(message.to)}\n\n"
            f"{message.body}\n"
            + "-" * 79
            + "\n"
        )
        # A console that can't show a character (e.g. "₹" on a Windows cp1252 terminal) must not
        # make sending fail: such characters are replaced in the printed copy only.
        encoding = getattr(self.stream, "encoding", None)
        if encoding:
            text = text.encode(encoding, errors="replace").decode(encoding)
        self.stream.write(text)


class EmailDeliveryError(Exception):
    """The email provider refused or could not be reached. The message never contains the API key."""


class BrevoEmailBackend(BaseEmailBackend):
    """Sends email through Brevo's transactional API over HTTPS.

    Used where outgoing SMTP is blocked (Render's free plan). One API call per message; plain-text
    body plus the HTML alternative if the message has one. Attachments are not supported (EBSE
    sends none).
    """

    api_url = "https://api.brevo.com/v3/smtp/email"

    def __init__(self, api_key=None, timeout=10, fail_silently=False, **kwargs):
        super().__init__(**kwargs)
        if not api_key:
            raise ImproperlyConfigured("BrevoEmailBackend needs an API key (BREVO_API_KEY).")
        self.api_key = api_key
        self.timeout = timeout
        self.fail_silently = fail_silently

    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            if not message.recipients():
                continue
            try:
                self._post(self.payload(message))
            except Exception:
                if not self.fail_silently:
                    raise
            else:
                sent += 1
        return sent

    @staticmethod
    def _contact(address):
        name, email = parseaddr(address)
        return {"email": email, "name": name} if name else {"email": email}

    def payload(self, message):
        if message.attachments:
            raise EmailDeliveryError("BrevoEmailBackend does not support attachments.")
        data = {
            "sender": self._contact(message.from_email or settings.DEFAULT_FROM_EMAIL),
            "to": [self._contact(a) for a in message.to],
            "subject": message.subject,
        }
        if message.cc:
            data["cc"] = [self._contact(a) for a in message.cc]
        if message.bcc:
            data["bcc"] = [self._contact(a) for a in message.bcc]
        if message.reply_to:
            data["replyTo"] = self._contact(message.reply_to[0])
        if message.extra_headers:
            data["headers"] = dict(message.extra_headers)
        if message.body:
            data["textContent"] = message.body
        for alternative in getattr(message, "alternatives", []):
            if alternative.mimetype == "text/html":
                data["htmlContent"] = alternative.content
        return data

    def _post(self, data):
        request = urllib.request.Request(
            self.api_url,
            data=json.dumps(data).encode("utf-8"),
            method="POST",
            headers={
                "api-key": self.api_key,
                "accept": "application/json",
                "content-type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:500]
            raise EmailDeliveryError(f"Brevo refused the email (HTTP {error.code}): {detail}") from None
        except (urllib.error.URLError, TimeoutError) as error:
            raise EmailDeliveryError(f"Could not reach Brevo: {error}") from None
