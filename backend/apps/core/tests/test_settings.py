"""Settings are read at import time, so each environment is checked in a fresh interpreter."""

import json
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

BACKEND_DIR = Path(__file__).resolve().parents[3]

PROBE = """
import json, django, os
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
django.setup()
from django.conf import settings as s
print(json.dumps({
    "DEBUG": s.DEBUG,
    "ALLOWED_HOSTS": s.ALLOWED_HOSTS,
    "SECURE_PROXY_SSL_HEADER": s.SECURE_PROXY_SSL_HEADER,
    "SESSION_COOKIE_SECURE": s.SESSION_COOKIE_SECURE,
    "CSRF_COOKIE_SECURE": s.CSRF_COOKIE_SECURE,
    "SECURE_SSL_REDIRECT": s.SECURE_SSL_REDIRECT,
    "SECURE_HSTS_SECONDS": s.SECURE_HSTS_SECONDS,
    "CSRF_TRUSTED_ORIGINS": s.CSRF_TRUSTED_ORIGINS,
    "CORS_ALLOWED_ORIGINS": s.CORS_ALLOWED_ORIGINS,
    "AUTH": s.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"],
    "NUM_PROXIES": s.REST_FRAMEWORK["NUM_PROXIES"],
    "MAIL_BACKEND": s.MAILERS["default"]["BACKEND"],
    "DOCS_PERMISSIONS": s.SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"],
}))
"""


# Cleared unless a test sets them, so values in backend/.env don't leak into the probes.
EMAIL_ENV = ("EMAIL_DELIVERY", "DEFAULT_FROM_EMAIL", "EMAIL_REPLY_TO", "EMAIL_HOST", "EMAIL_PORT",
             "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "EMAIL_USE_TLS", "BREVO_API_KEY")


def load_settings(**env):
    full_env = {**os.environ, "DJANGO_SECRET_KEY": "test-only-secret", **env}
    for name in ("DJANGO_ALLOWED_HOSTS", "DJANGO_CSRF_TRUSTED_ORIGINS", "DJANGO_CORS_ALLOWED_ORIGINS",
                 "DJANGO_SECURE_SSL_REDIRECT", "DJANGO_SECURE_HSTS_SECONDS", "NUM_PROXIES",
                 *EMAIL_ENV):
        if name not in env:
            full_env[name] = ""  # an empty value wins over backend/.env (dotenv doesn't override)
    result = subprocess.run(
        [sys.executable, "-c", PROBE],
        cwd=BACKEND_DIR,
        env=full_env,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


class SettingsTests(SimpleTestCase):
    def test_local_debug(self):
        s = load_settings(DJANGO_DEBUG="True", NUM_PROXIES="0")
        self.assertTrue(s["DEBUG"])
        self.assertFalse(s["SESSION_COOKIE_SECURE"])
        self.assertIsNone(s["SECURE_PROXY_SSL_HEADER"])
        self.assertIn("http://localhost:5173", s["CORS_ALLOWED_ORIGINS"])
        self.assertIn("rest_framework.authentication.SessionAuthentication", s["AUTH"])
        self.assertEqual(s["DOCS_PERMISSIONS"], ["rest_framework.permissions.AllowAny"])
        self.assertEqual(s["MAIL_BACKEND"], "apps.core.mail.ReadableConsoleEmailBackend")

    def test_staging_defaults_are_safe(self):
        s = load_settings(DJANGO_DEBUG="False", NUM_PROXIES="1")
        self.assertFalse(s["DEBUG"])
        # Nothing set → behaves like before (no host lock-out, no forced redirect, no HSTS).
        self.assertEqual(s["ALLOWED_HOSTS"], ["*"])
        self.assertFalse(s["SECURE_SSL_REDIRECT"])
        self.assertEqual(s["SECURE_HSTS_SECONDS"], 0)
        # HTTPS-aware behind Render's proxy, secure cookies.
        self.assertEqual(s["SECURE_PROXY_SSL_HEADER"], ["HTTP_X_FORWARDED_PROTO", "https"])
        self.assertTrue(s["SESSION_COOKIE_SECURE"])
        self.assertTrue(s["CSRF_COOKIE_SECURE"])
        # No localhost CORS, JWT only.
        self.assertNotIn("http://localhost:5173", s["CORS_ALLOWED_ORIGINS"])
        self.assertEqual(s["AUTH"], ["rest_framework_simplejwt.authentication.JWTAuthentication"])
        self.assertEqual(s["NUM_PROXIES"], 1)
        # API docs only for staff outside DEBUG.
        self.assertEqual(s["DOCS_PERMISSIONS"], ["rest_framework.permissions.IsAdminUser"])

    def test_staging_with_explicit_values(self):
        s = load_settings(
            DJANGO_DEBUG="False",
            DJANGO_ALLOWED_HOSTS="ebse-api.onrender.com, localhost",
            DJANGO_CSRF_TRUSTED_ORIGINS="https://ebse-api.onrender.com",
            DJANGO_CORS_ALLOWED_ORIGINS="https://ebse.vercel.app",
            DJANGO_SECURE_SSL_REDIRECT="True",
            DJANGO_SECURE_HSTS_SECONDS="3600",
            EMAIL_DELIVERY="brevo",
            BREVO_API_KEY="test-brevo-key",
            DEFAULT_FROM_EMAIL="EBSE <team@example.com>",
        )
        self.assertEqual(s["ALLOWED_HOSTS"], ["ebse-api.onrender.com", "localhost"])
        self.assertEqual(s["CSRF_TRUSTED_ORIGINS"], ["https://ebse-api.onrender.com"])
        self.assertEqual(s["CORS_ALLOWED_ORIGINS"], ["https://ebse.vercel.app"])
        self.assertTrue(s["SECURE_SSL_REDIRECT"])
        self.assertEqual(s["SECURE_HSTS_SECONDS"], 3600)
        self.assertEqual(s["MAIL_BACKEND"], "apps.core.mail.BrevoEmailBackend")


S3_ENV = {
    "DJANGO_DEBUG": "False",
    "MEDIA_STORAGE": "s3",
    "MEDIA_S3_BUCKET": "ebse-media",
    "MEDIA_S3_ENDPOINT_URL": "https://abc123.supabase.co/storage/v1/s3",
    "MEDIA_S3_REGION": "ap-south-1",
    "MEDIA_S3_ACCESS_KEY_ID": "test-key-id",
    "MEDIA_S3_SECRET_ACCESS_KEY": "test-secret",
    "MEDIA_PUBLIC_DOMAIN": "abc123.supabase.co/storage/v1/object/public/ebse-media",
}

MEDIA_PROBE = """
import json, django, os
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
django.setup()
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.checks import run_checks
print(json.dumps({
    "backend": settings.STORAGES["default"]["BACKEND"],
    "url": default_storage.url("listings/abc/photo one.jpg"),
    "deploy_errors": [e.id for e in run_checks(include_deployment_checks=True) if e.id.startswith("core.")],
}))
"""


def run_probe(probe, **env):
    full_env = {**os.environ, "DJANGO_SECRET_KEY": "test-only-secret", **{n: "" for n in EMAIL_ENV}, **env}
    return subprocess.run([sys.executable, "-c", probe], cwd=BACKEND_DIR, env=full_env, capture_output=True, text=True)


class MediaStorageSettingsTests(SimpleTestCase):
    def test_local_storage_is_default_and_flagged_for_deploy(self):
        result = run_probe(MEDIA_PROBE, DJANGO_DEBUG="False", MEDIA_STORAGE="")
        data = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(data["backend"], "django.core.files.storage.FileSystemStorage")
        self.assertEqual(data["url"], "/media/listings/abc/photo%20one.jpg")
        self.assertIn("core.E002", data["deploy_errors"])

    def test_s3_storage_builds_public_supabase_urls(self):
        result = run_probe(MEDIA_PROBE, **S3_ENV)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(data["backend"], "storages.backends.s3.S3Storage")
        self.assertEqual(
            data["url"],
            "https://abc123.supabase.co/storage/v1/object/public/ebse-media/listings/abc/photo%20one.jpg",
        )
        self.assertNotIn("core.E002", data["deploy_errors"])
        self.assertNotIn("test-secret", result.stdout)

    def test_incomplete_s3_configuration_fails_at_startup(self):
        env = {**S3_ENV, "MEDIA_S3_SECRET_ACCESS_KEY": "", "MEDIA_PUBLIC_DOMAIN": ""}
        result = run_probe(MEDIA_PROBE, **env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("MEDIA_S3_SECRET_ACCESS_KEY", result.stderr)
        self.assertIn("MEDIA_PUBLIC_DOMAIN", result.stderr)

    def test_unknown_storage_is_rejected(self):
        self.assertNotEqual(run_probe(MEDIA_PROBE, MEDIA_STORAGE="ftp").returncode, 0)


EMAIL_PROBE = """
import json, django, os
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
django.setup()
from django.conf import settings
from django.core.mail import mailers
mailer = mailers.default
options = settings.MAILERS["default"].get("OPTIONS", {})
print(json.dumps({
    "backend": type(mailer).__module__ + "." + type(mailer).__qualname__,
    "host": options.get("host"),
    "port": options.get("port"),
    "username": options.get("username"),
    "use_tls": options.get("use_tls"),
    "password_ok": options.get("password") == "abcdefghijklmnop",
    "reply_to": settings.EMAIL_REPLY_TO,
}))
"""


class EmailSettingsTests(SimpleTestCase):
    def test_gmail_smtp(self):
        result = run_probe(
            EMAIL_PROBE,
            EMAIL_DELIVERY="smtp",
            DEFAULT_FROM_EMAIL="EBSE <team@example.com>",
            EMAIL_HOST_USER="team@example.com",
            EMAIL_HOST_PASSWORD="abcd efgh ijkl mnop",  # as Gmail displays app passwords
            EMAIL_REPLY_TO="team@example.com",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(data["backend"], "django.core.mail.backends.smtp.EmailBackend")
        self.assertEqual((data["host"], data["port"], data["use_tls"]), ("smtp.gmail.com", 587, True))
        self.assertEqual(data["username"], "team@example.com")
        self.assertTrue(data["password_ok"])
        self.assertEqual(data["reply_to"], ["team@example.com"])
        self.assertNotIn("abcd", result.stdout)

    def test_brevo(self):
        result = run_probe(EMAIL_PROBE, EMAIL_DELIVERY="brevo", BREVO_API_KEY="test-brevo-key",
                           DEFAULT_FROM_EMAIL="EBSE <team@example.com>")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(data["backend"], "apps.core.mail.BrevoEmailBackend")
        self.assertNotIn("test-brevo-key", result.stdout)

    def test_missing_values_fail_at_startup_and_are_named(self):
        result = run_probe(EMAIL_PROBE, EMAIL_DELIVERY="smtp", EMAIL_HOST_USER="team@example.com")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DEFAULT_FROM_EMAIL", result.stderr)
        self.assertIn("EMAIL_HOST_PASSWORD", result.stderr)

        result = run_probe(EMAIL_PROBE, EMAIL_DELIVERY="brevo", DEFAULT_FROM_EMAIL="EBSE <team@example.com>")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("BREVO_API_KEY", result.stderr)

    def test_unknown_delivery_is_rejected(self):
        self.assertNotEqual(run_probe(EMAIL_PROBE, EMAIL_DELIVERY="carrier-pigeon").returncode, 0)
