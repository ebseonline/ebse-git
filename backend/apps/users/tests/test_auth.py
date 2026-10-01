from datetime import timedelta

from django.core import mail
from django.urls import reverse
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.core.testing import PASSWORD, APITestBase, make_user


class RegisterTests(APITestBase):
    url = reverse("auth-register")

    def payload(self, **overrides):
        data = {
            "username": "asha",
            "email": "Asha@Example.com",
            "password": PASSWORD,
            "first_name": "Asha",
            "last_name": "Nair",
            "phone": "+919876543210",
        }
        data.update(overrides)
        return data

    def test_register_returns_user_and_tokens_and_sends_verification(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(set(response.data), {"access", "refresh", "user"})
        user = response.data["user"]
        self.assertEqual(user["email"], "asha@example.com")
        self.assertFalse(user["is_email_verified"])
        self.assertFalse(user["is_creator"])
        self.assertNotIn("password", user)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/verify-email?token=", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["asha@example.com"])

    def test_duplicate_username_and_email_ignore_case(self):
        make_user(username="asha", email="asha@example.com")
        response = self.client.post(self.url, self.payload(username="ASHA", email="ASHA@example.com"), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "validation_error")
        self.assertIn("username", response.data["errors"])
        self.assertIn("email", response.data["errors"])

    def test_password_rules_applied(self):
        for weak in ("short", "12345678901", "password123", "asha@example.com"):
            response = self.client.post(self.url, self.payload(password=weak), format="json")
            self.assertEqual(response.status_code, 400, weak)
            self.assertIn("password", response.data["errors"])

    def test_required_fields_and_formats(self):
        response = self.client.post(self.url, {"username": "a@b", "phone": "abc"}, format="json")
        errors = response.data["errors"]
        for field in ("username", "email", "password", "first_name", "last_name", "phone"):
            self.assertIn(field, errors)

    def test_phone_optional(self):
        response = self.client.post(self.url, self.payload(phone=""), format="json")
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.data["user"]["phone"])


class LoginTests(APITestBase):
    url = reverse("auth-token")

    def setUp(self):
        super().setUp()
        self.user = make_user(username="Asha", email="asha@example.com")

    def login(self, identifier, password=PASSWORD):
        return self.client.post(self.url, {"identifier": identifier, "password": password}, format="json")

    def test_login_with_username_or_email_any_case(self):
        for identifier in ("Asha", "asha", " asha ", "asha@example.com", "ASHA@Example.com"):
            response = self.login(identifier)
            self.assertEqual(response.status_code, 200, identifier)
            self.assertEqual(set(response.data), {"access", "refresh", "user"})
            self.assertEqual(response.data["user"]["id"], str(self.user.pk))

    def test_login_updates_last_login(self):
        self.login("asha")
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_login)

    def test_failures_are_generic(self):
        inactive = make_user(username="ravi", email="ravi@example.com")
        inactive.is_active = False
        inactive.save()
        responses = [
            self.login("asha", "wrong-password"),
            self.login("nobody"),
            self.login("nobody@example.com"),
            self.login("ravi"),
        ]
        for response in responses:
            self.assertEqual(response.status_code, 401)
            self.assertEqual(
                response.data,
                {"code": "invalid_credentials", "detail": "Invalid username/email or password."},
            )

    def test_stale_access_token_does_not_block_login(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer expired-or-garbage")
        self.assertEqual(self.login("asha").status_code, 200)

    def test_login_is_rate_limited(self):
        for _ in range(10):
            self.login("asha", "wrong-password")
        response = self.login("asha")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data["code"], "throttled")
        self.assertIn("Retry-After", response.headers)

    def test_admin_login_accepts_email(self):
        self.user.is_staff = True
        self.user.save()
        response = self.client.post(
            reverse("admin:login"),
            {"username": "ASHA@example.com", "password": PASSWORD, "next": "/admin/"},
        )
        self.assertEqual(response.status_code, 302)


class TokenLifecycleTests(APITestBase):
    def setUp(self):
        super().setUp()
        self.user = make_user()
        response = self.client.post(
            reverse("auth-token"), {"identifier": "asha", "password": PASSWORD}, format="json"
        )
        self.access, self.refresh = response.data["access"], response.data["refresh"]

    def refresh_with(self, token):
        return self.client.post(reverse("auth-token-refresh"), {"refresh": token}, format="json")

    def test_access_token_authenticates(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.access}")
        self.assertEqual(self.client.get(reverse("users-me")).status_code, 200)

    def test_expired_access_token_rejected_with_refresh_hint(self):
        token = AccessToken.for_user(self.user)
        token.set_exp(lifetime=-timedelta(seconds=1))
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = self.client.get(reverse("users-me"))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["code"], "token_not_valid")

    def test_refresh_rotates_and_old_token_is_blacklisted(self):
        response = self.refresh_with(self.refresh)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"access", "refresh"})
        self.assertNotEqual(response.data["refresh"], self.refresh)

        reused = self.refresh_with(self.refresh)
        self.assertEqual(reused.status_code, 401)
        self.assertEqual(reused.data["code"], "token_not_valid")

        self.assertEqual(self.refresh_with(response.data["refresh"]).status_code, 200)

    def test_refresh_requires_token(self):
        response = self.client.post(reverse("auth-token-refresh"), {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("refresh", response.data["errors"])

    def test_refresh_with_garbage(self):
        self.assertEqual(self.refresh_with("garbage").status_code, 401)

    def test_refresh_fails_for_deactivated_user(self):
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.refresh_with(self.refresh).status_code, 401)

    def test_access_token_rejected_for_deactivated_user(self):
        self.user.is_active = False
        self.user.save()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.access}")
        self.assertEqual(self.client.get(reverse("users-me")).status_code, 401)

    def test_logout_blacklists_refresh_and_is_idempotent(self):
        url = reverse("auth-logout")
        self.assertEqual(self.client.post(url, {"refresh": self.refresh}, format="json").status_code, 205)
        self.assertEqual(self.refresh_with(self.refresh).status_code, 401)
        self.assertEqual(self.client.post(url, {"refresh": self.refresh}, format="json").status_code, 205)
        self.assertEqual(self.client.post(url, {"refresh": "garbage"}, format="json").status_code, 205)
        self.assertEqual(self.client.post(url, {}, format="json").status_code, 400)

    def test_token_payload_has_no_role_data(self):
        payload = RefreshToken(self.refresh).payload
        self.assertEqual(set(payload), {"token_type", "exp", "iat", "jti", "user_id"})
