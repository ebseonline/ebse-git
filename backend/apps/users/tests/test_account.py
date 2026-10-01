import re
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.tokens import default_token_generator
from django.core import mail, signing
from django.test import override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.core.testing import PASSWORD, APITestBase, make_user
from apps.users import services
from apps.users.tokens import EMAIL_VERIFICATION_SALT, make_email_verification_token


def link_params(body):
    """Query parameters of the first link in an email, decoded like the browser would."""
    url = re.search(r"https?://\S+", body).group(0)
    return {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}


class EmailVerificationTests(APITestBase):
    url = reverse("auth-email-verify")

    def setUp(self):
        super().setUp()
        self.user = make_user(verified=False)

    def verify(self, token):
        return self.client.post(self.url, {"token": token}, format="json")

    def test_valid_token_verifies(self):
        response = self.verify(make_email_verification_token(self.user))
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_email_verified)
        self.assertEqual(self.verify(make_email_verification_token(self.user)).status_code, 200)

    def test_link_from_email_works(self):
        services.send_verification_email(self.user)
        token = link_params(mail.outbox[0].body)["token"]
        self.assertEqual(self.verify(token).status_code, 200)

    def test_tampered_token(self):
        response = self.verify(make_email_verification_token(self.user) + "x")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "invalid_token")

    def test_token_for_old_email_is_invalid(self):
        token = make_email_verification_token(self.user)
        self.user.email = "new@example.com"
        self.user.save()
        self.assertEqual(self.verify(token).data["code"], "invalid_token")

    @override_settings(EMAIL_VERIFICATION_TIMEOUT=60)
    def test_expired_token(self):
        token = make_email_verification_token(self.user)
        with mock.patch("django.core.signing.time.time", return_value=signing.time.time() + 120):
            response = self.verify(token)
        self.assertEqual(response.data["code"], "token_expired")

    def test_token_signed_for_another_purpose_is_invalid(self):
        token = signing.dumps({"uid": str(self.user.pk), "email": self.user.email}, salt="other")
        self.assertNotEqual(EMAIL_VERIFICATION_SALT, "other")
        self.assertEqual(self.verify(token).data["code"], "invalid_token")

    def test_resend_requires_login_and_is_throttled(self):
        url = reverse("auth-email-resend")
        self.assertEqual(self.client.post(url).status_code, 401)
        self.authenticate(self.user)
        for _ in range(3):
            self.assertEqual(self.client.post(url).status_code, 204)
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual(self.client.post(url).status_code, 429)

    def test_resend_noop_when_verified(self):
        user = make_user("ravi", "ravi@example.com", verified=True)
        self.authenticate(user)
        self.assertEqual(self.client.post(reverse("auth-email-resend")).status_code, 204)
        self.assertEqual(len(mail.outbox), 0)


class PasswordResetTests(APITestBase):
    def setUp(self):
        super().setUp()
        self.user = make_user()

    def request_reset(self, email):
        return self.client.post(reverse("auth-password-reset"), {"email": email}, format="json")

    def confirm(self, uid, token, new_password="New-ebse-pass-77"):
        return self.client.post(
            reverse("auth-password-reset-confirm"),
            {"uid": uid, "token": token, "new_password": new_password},
            format="json",
        )

    def test_same_response_whether_or_not_account_exists(self):
        self.assertEqual(self.request_reset("ASHA@example.com").status_code, 204)
        self.assertEqual(self.request_reset("nobody@example.com").status_code, 204)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["asha@example.com"])

    def test_full_reset_flow_revokes_sessions(self):
        old_refresh = self.client.post(
            reverse("auth-token"), {"identifier": "asha", "password": PASSWORD}, format="json"
        ).data["refresh"]
        self.request_reset("asha@example.com")
        params = link_params(mail.outbox[0].body)

        self.assertEqual(self.confirm(params["uid"], params["token"]).status_code, 204)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-ebse-pass-77"))

        refreshed = self.client.post(reverse("auth-token-refresh"), {"refresh": old_refresh}, format="json")
        self.assertEqual(refreshed.status_code, 401)

        reused = self.confirm(params["uid"], params["token"], "Another-pass-88")
        self.assertEqual(reused.status_code, 400)
        self.assertEqual(reused.data["code"], "invalid_token")

    def test_invalid_links(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        for bad_uid, token in (("garbage", "x"), (uid, "wrong-token"), ("", "")):
            response = self.confirm(bad_uid, token)
            self.assertEqual(response.status_code, 400)

    def test_weak_new_password_rejected(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        response = self.confirm(uid, default_token_generator.make_token(self.user), "12345678")
        self.assertEqual(response.status_code, 400)
        self.assertIn("new_password", response.data["errors"])

    def test_inactive_user_gets_no_email(self):
        self.user.is_active = False
        self.user.save()
        self.request_reset("asha@example.com")
        self.assertEqual(len(mail.outbox), 0)


class PasswordChangeTests(APITestBase):
    url = reverse("auth-password-change")

    def setUp(self):
        super().setUp()
        self.user = make_user()
        self.other_session = self.client.post(
            reverse("auth-token"), {"identifier": "asha", "password": PASSWORD}, format="json"
        ).data["refresh"]
        self.authenticate(self.user)

    def test_change_password(self):
        response = self.client.post(
            self.url, {"current_password": PASSWORD, "new_password": "New-ebse-pass-77"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"access", "refresh"})
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-ebse-pass-77"))
        # Other sessions are signed out; the returned tokens work.
        refresh_url = reverse("auth-token-refresh")
        self.assertEqual(self.client.post(refresh_url, {"refresh": self.other_session}, format="json").status_code, 401)
        self.assertEqual(self.client.post(refresh_url, {"refresh": response.data["refresh"]}, format="json").status_code, 200)

    def test_wrong_current_password(self):
        response = self.client.post(
            self.url, {"current_password": "nope", "new_password": "New-ebse-pass-77"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("current_password", response.data["errors"])

    def test_weak_new_password(self):
        response = self.client.post(self.url, {"current_password": PASSWORD, "new_password": "asha"}, format="json")
        self.assertIn("new_password", response.data["errors"])


class MeTests(APITestBase):
    url = reverse("users-me")

    def setUp(self):
        super().setUp()
        self.user = make_user(phone="9876543210")
        self.authenticate(self.user)

    def test_get_me(self):
        data = self.client.get(self.url).data
        self.assertEqual(data["username"], "asha")
        self.assertEqual(data["is_creator"], False)
        self.assertIsNone(data["creator_status"])
        self.assertFalse(data["is_verified_creator"])
        self.assertNotIn("password", data)

    def test_patch_allowed_fields_only(self):
        response = self.client.patch(
            self.url,
            {
                "first_name": "Asha K",
                "phone": "",
                "username": "hacker",
                "email": "x@example.com",
                "is_email_verified": False,
                "is_staff": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Asha K")
        self.assertIsNone(self.user.phone)
        self.assertEqual(self.user.username, "asha")
        self.assertEqual(self.user.email, "asha@example.com")
        self.assertTrue(self.user.is_email_verified)
        self.assertFalse(self.user.is_staff)

    def test_patch_validation(self):
        response = self.client.patch(self.url, {"first_name": "", "phone": "12ab"}, format="json")
        self.assertEqual(set(response.data["errors"]), {"first_name", "phone"})

    def test_put_not_allowed(self):
        self.assertEqual(self.client.put(self.url, {}, format="json").status_code, 405)
