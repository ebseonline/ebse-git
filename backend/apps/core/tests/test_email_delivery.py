import io
import json
import urllib.error
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings

from apps.core.mail import BrevoEmailBackend, EmailDeliveryError
from apps.core.testing import make_user
from apps.creators import services as creator_services
from apps.creators.models import CreatorProfile
from apps.creators.tests.test_creators import make_profile
from apps.users import emails as user_emails

Status = CreatorProfile.ApprovalStatus


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def brevo(**options):
    return BrevoEmailBackend(alias="default", api_key="test-key", **options)


@override_settings(DEFAULT_FROM_EMAIL="EBSE <team@example.com>")
class BrevoBackendTests(SimpleTestCase):
    def message(self):
        message = EmailMultiAlternatives(
            subject="Confirm your email",
            body="Plain text",
            to=["Asha Nair <asha@example.com>"],
            reply_to=["help@example.com"],
        )
        message.attach_alternative("<p>HTML</p>", "text/html")
        return message

    def test_payload(self):
        payload = brevo().payload(self.message())
        self.assertEqual(payload["sender"], {"email": "team@example.com", "name": "EBSE"})
        self.assertEqual(payload["to"], [{"email": "asha@example.com", "name": "Asha Nair"}])
        self.assertEqual(payload["replyTo"], {"email": "help@example.com"})
        self.assertEqual(payload["subject"], "Confirm your email")
        self.assertEqual(payload["textContent"], "Plain text")
        self.assertEqual(payload["htmlContent"], "<p>HTML</p>")

    def test_sends_one_api_call_per_message_with_the_key_in_a_header(self):
        with mock.patch("apps.core.mail.urllib.request.urlopen", return_value=FakeResponse(b"{}")) as urlopen:
            sent = brevo(timeout=7).send_messages([self.message(), self.message()])
        self.assertEqual(sent, 2)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(request.get_header("Api-key"), "test-key")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 7)
        self.assertEqual(json.loads(request.data)["to"][0]["email"], "asha@example.com")

    def test_refusal_is_raised_without_the_key(self):
        error = urllib.error.HTTPError(
            "https://api.brevo.com", 401, "Unauthorized", {}, io.BytesIO(b'{"message":"Key not found"}')
        )
        with mock.patch("apps.core.mail.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(EmailDeliveryError) as ctx:
                brevo().send_messages([self.message()])
        self.assertIn("HTTP 401", str(ctx.exception))
        self.assertIn("Key not found", str(ctx.exception))
        self.assertNotIn("test-key", str(ctx.exception))

    def test_fail_silently(self):
        with mock.patch("apps.core.mail.urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            self.assertEqual(brevo(fail_silently=True).send_messages([self.message()]), 0)

    def test_needs_an_api_key(self):
        with self.assertRaises(ImproperlyConfigured):
            BrevoEmailBackend(alias="default", api_key="")

    def test_attachments_are_refused(self):
        message = EmailMessage(subject="x", body="y", to=["a@example.com"])
        message.attach("a.txt", "data", "text/plain")
        with self.assertRaises(EmailDeliveryError):
            brevo().payload(message)


@override_settings(EMAIL_REPLY_TO=["ebse@example.com"], FRONTEND_URL="https://app.example.com")
class TemplatedEmailTests(TestCase):
    def test_verification_email_has_text_and_branded_html(self):
        user = make_user(verified=False)
        user_emails.send_verification_email(user, "tok123")
        message = mail.outbox[0]
        self.assertEqual(message.reply_to, ["ebse@example.com"])
        self.assertIn("https://app.example.com/verify-email?token=tok123", message.body)
        html, mimetype = message.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        self.assertIn('href="https://app.example.com/verify-email?token=tok123"', html)
        self.assertIn("Confirm my email", html)
        self.assertIn("Hi Asha", html)

    def test_names_are_escaped_in_html(self):
        user = make_user(first_name="<b>Asha</b>")
        user_emails.send_password_reset_email(user, "uid", "tok")
        html = mail.outbox[0].alternatives[0].content
        self.assertIn("&lt;b&gt;Asha&lt;/b&gt;", html)
        self.assertIn("Choose a new password", html)

    def test_delivery_failure_does_not_break_registration_emails(self):
        user = make_user(verified=False)
        with mock.patch("apps.users.emails.send_templated_email", side_effect=EmailDeliveryError("down")):
            with self.assertLogs("apps.users.emails", level="ERROR"):
                user_emails.send_verification_email(user, "tok")


class CreatorReviewEmailTests(TestCase):
    def setUp(self):
        patcher = mock.patch("apps.core.notifications.transaction.on_commit", side_effect=lambda send: send())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.admin = get_user_model().objects.create_superuser("root", "root@example.com", "Ebse-test-pass-42")

    def test_staff_are_told_when_a_profile_is_submitted(self):
        profile = make_profile()
        creator_services.submit_for_review(profile)
        self.assertEqual([m.to for m in mail.outbox], [["root@example.com"]])
        self.assertIn("Creator profile to review: Asha Crafts", mail.outbox[0].subject)

    def test_creator_is_told_about_each_decision(self):
        profile = make_profile(status=Status.PENDING_REVIEW)
        creator_services.reject(profile, self.admin, "Please add a clearer bio.")
        profile.refresh_from_db()
        creator_services.submit_for_review(profile)
        mail.outbox.clear()

        creator_services.approve(profile, self.admin)
        creator_services.suspend(profile, self.admin, "Reported listing.")
        creator_services.reinstate(profile, self.admin)

        subjects = [m.subject for m in mail.outbox]
        self.assertEqual(
            subjects,
            [
                "EBSE: Your creator profile is approved",
                "EBSE: Your creator profile is suspended",
                "EBSE: Your creator profile is active again",
            ],
        )
        self.assertTrue(all(m.to == ["asha@example.com"] for m in mail.outbox))
        self.assertIn("Note from EBSE: Reported listing.", mail.outbox[1].body)
        self.assertIn("/creator", mail.outbox[0].body)

    def test_rejection_includes_the_note(self):
        profile = make_profile(status=Status.PENDING_REVIEW)
        creator_services.reject(profile, self.admin, "Please add a clearer bio.")
        self.assertEqual(mail.outbox[0].subject, "EBSE: Your creator profile needs changes")
        self.assertIn("Please add a clearer bio.", mail.outbox[0].alternatives[0].content)


class SendTestEmailCommandTests(TestCase):
    def test_sends_and_reports(self):
        out = io.StringIO()
        call_command("send_test_email", "asha@example.com", stdout=out)
        self.assertEqual(mail.outbox[0].subject, "EBSE test email")
        self.assertIn("Delivery:", out.getvalue())

    def test_failure_is_shown(self):
        with mock.patch(
            "apps.core.management.commands.send_test_email.send_templated_email",
            side_effect=EmailDeliveryError("Brevo refused the email (HTTP 401)"),
        ):
            with self.assertRaises(CommandError) as ctx:
                call_command("send_test_email", "asha@example.com", stdout=io.StringIO())
        self.assertIn("HTTP 401", str(ctx.exception))
