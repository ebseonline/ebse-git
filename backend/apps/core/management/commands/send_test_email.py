"""Check the email setup by sending one test email.

    python manage.py send_test_email you@example.com

Prints which delivery method is configured (never the password or API key) and whether the
provider accepted the email. Delivery errors are shown instead of being logged and ignored.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core.emailing import send_templated_email


class Command(BaseCommand):
    help = "Send a test email through the configured email delivery (EMAIL_DELIVERY)."

    def add_arguments(self, parser):
        parser.add_argument("to", help="Address to send the test email to.")

    def handle(self, *args, to, **options):
        self.stdout.write(f"Delivery: {settings.EMAIL_DELIVERY}")
        self.stdout.write(f"From: {settings.DEFAULT_FROM_EMAIL}")
        self.stdout.write(f"Reply-To: {', '.join(settings.EMAIL_REPLY_TO) or '(not set)'}")
        try:
            send_templated_email(
                to,
                "EBSE test email",
                "core/test_email",
                {"delivery": settings.EMAIL_DELIVERY},
            )
        except Exception as error:
            raise CommandError(f"Sending failed: {error}") from error
        if settings.EMAIL_DELIVERY == "console":
            self.stdout.write(self.style.WARNING("Console delivery: the email was printed above, not sent."))
        else:
            self.stdout.write(self.style.SUCCESS(f"Sent to {to}. Check the inbox (and the spam folder)."))
