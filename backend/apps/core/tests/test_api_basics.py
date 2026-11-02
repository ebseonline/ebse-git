from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.core.exceptions import DomainError, InvalidStatusTransition, api_exception_handler
from apps.core.permissions import IsApprovedCreator, IsCreator, IsEmailVerified, IsOwner
from apps.core.testing import APITestBase, make_user


class HealthCheckTests(APITestBase):
    def test_public_and_ignores_bad_tokens(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")
        response = self.client.get(reverse("health-check"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "ok")


class DefaultPermissionTests(APITestBase):
    def test_endpoints_require_login_by_default(self):
        response = self.client.get(reverse("users-me"))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["code"], "not_authenticated")


class ExceptionHandlerTests(SimpleTestCase):
    def handle(self, exc):
        return api_exception_handler(exc, {})

    def test_validation_errors_have_code_and_field_errors(self):
        response = self.handle(ValidationError({"email": ["Bad email."]}))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "validation_error")
        self.assertEqual(response.data["errors"], {"email": ["Bad email."]})

    def test_non_field_validation_error_list(self):
        response = self.handle(ValidationError(["Nope."]))
        self.assertEqual(response.data["errors"], {"non_field_errors": ["Nope."]})

    def test_api_exception_code_comes_from_detail(self):
        response = self.handle(PermissionDenied("No.", code="email_not_verified"))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data, {"code": "email_not_verified", "detail": "No."})

    def test_default_code(self):
        self.assertEqual(self.handle(NotFound()).data["code"], "not_found")

    def test_domain_errors(self):
        response = self.handle(InvalidStatusTransition("Can't."))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data, {"code": "invalid_status_transition", "detail": "Can't."})

        response = self.handle(DomainError("Incomplete.", code="profile_incomplete", errors={"bio": ["Required."]}))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["errors"], {"bio": ["Required."]})

    @override_settings(DEBUG=False)
    def test_unexpected_error_is_generic_500(self):
        with self.assertLogs("apps.core.exceptions", level="ERROR"):
            response = self.handle(RuntimeError("secret internals"))
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.data["code"], "server_error")
        self.assertNotIn("secret", response.data["detail"])


class PermissionClassTests(APITestBase):
    def request_for(self, user):
        request = RequestFactory().get("/")
        request.user = user
        return request

    def test_email_verified(self):
        self.assertTrue(IsEmailVerified().has_permission(self.request_for(make_user()), None))
        unverified = make_user("ravi", "ravi@example.com", verified=False)
        self.assertFalse(IsEmailVerified().has_permission(self.request_for(unverified), None))

    def test_creator_and_approved_creator(self):
        from apps.creators.models import CreatorProfile

        user = make_user()
        request = self.request_for(user)
        self.assertFalse(IsCreator().has_permission(request, None))

        profile = CreatorProfile.objects.create(user=user, display_name="Asha Crafts")
        user.refresh_from_db()
        request = self.request_for(user)
        self.assertTrue(IsCreator().has_permission(request, None))
        self.assertFalse(IsApprovedCreator().has_permission(request, None))

        profile.approval_status = CreatorProfile.ApprovalStatus.APPROVED
        profile.save()
        user.refresh_from_db()
        self.assertTrue(IsApprovedCreator().has_permission(self.request_for(user), None))

    def test_owner(self):
        from apps.creators.models import CreatorProfile

        owner, other = make_user(), make_user("ravi", "ravi@example.com")
        profile = CreatorProfile.objects.create(user=owner, display_name="Asha Crafts")
        self.assertTrue(IsOwner().has_object_permission(self.request_for(owner), None, profile))
        self.assertFalse(IsOwner().has_object_permission(self.request_for(other), None, profile))


class CorsTests(APITestBase):
    @override_settings(CORS_ALLOWED_ORIGINS=["https://app.example.com"])
    def test_allowed_origin_and_authorization_header(self):
        response = self.client.options(
            reverse("health-check"),
            HTTP_ORIGIN="https://app.example.com",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "https://app.example.com")
        self.assertIn("authorization", response.headers["Access-Control-Allow-Headers"])

    @override_settings(CORS_ALLOWED_ORIGINS=["https://app.example.com"])
    def test_unknown_origin_gets_no_cors_header(self):
        response = self.client.get(reverse("health-check"), HTTP_ORIGIN="https://evil.example.com")
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)


class ReadableConsoleEmailBackendTests(SimpleTestCase):
    def test_long_links_are_printed_unencoded(self):
        import io

        from django.core.mail import EmailMessage

        from apps.core.mail import ReadableConsoleEmailBackend

        link = "https://app.example.com/verify-email?token=" + "a" * 150 + "%3Ab"
        stream = io.StringIO()
        backend = ReadableConsoleEmailBackend(stream=stream)
        backend.send_messages([EmailMessage(subject="Hi", body=f"Open:\n{link}\n", to=["a@example.com"])])
        output = stream.getvalue()
        self.assertIn(link, output)
        self.assertIn("To: a@example.com", output)
        self.assertNotIn("=3D", output)


class ConsoleEncodingTests(SimpleTestCase):
    def test_characters_the_console_cannot_show_do_not_break_sending(self):
        import io

        from django.core.mail import EmailMessage

        from apps.core.mail import ReadableConsoleEmailBackend

        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252")  # like a Windows terminal
        backend = ReadableConsoleEmailBackend(stream=stream)
        sent = backend.send_messages([EmailMessage(subject="Quote", body="Total ₹4,950", to=["a@example.com"])])
        stream.flush()
        self.assertEqual(sent, 1)
        self.assertIn(b"Total ?4,950", raw.getvalue())


class DeployCheckTests(SimpleTestCase):
    def test_dev_email_backend_flagged_for_deploy(self):
        from apps.core.checks import check_dev_email_backend

        with override_settings(MAILERS={"default": {"BACKEND": "apps.core.mail.ReadableConsoleEmailBackend"}}):
            self.assertEqual([e.id for e in check_dev_email_backend(None)], ["core.E001"])
        with override_settings(MAILERS={"default": {"BACKEND": "django.core.mail.backends.smtp.EmailBackend"}}):
            self.assertEqual(check_dev_email_backend(None), [])
