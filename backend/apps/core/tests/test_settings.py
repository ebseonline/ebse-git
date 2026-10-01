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


def load_settings(**env):
    full_env = {**os.environ, "DJANGO_SECRET_KEY": "test-only-secret", **env}
    for name in ("DJANGO_ALLOWED_HOSTS", "DJANGO_CSRF_TRUSTED_ORIGINS", "DJANGO_CORS_ALLOWED_ORIGINS",
                 "DJANGO_SECURE_SSL_REDIRECT", "DJANGO_SECURE_HSTS_SECONDS", "NUM_PROXIES",
                 "DJANGO_EMAIL_BACKEND"):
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
        s = load_settings(DJANGO_DEBUG="True", NUM_PROXIES="0", DJANGO_EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
        self.assertTrue(s["DEBUG"])
        self.assertFalse(s["SESSION_COOKIE_SECURE"])
        self.assertIsNone(s["SECURE_PROXY_SSL_HEADER"])
        self.assertIn("http://localhost:5173", s["CORS_ALLOWED_ORIGINS"])
        self.assertIn("rest_framework.authentication.SessionAuthentication", s["AUTH"])
        self.assertEqual(s["DOCS_PERMISSIONS"], ["rest_framework.permissions.AllowAny"])

    def test_staging_defaults_are_safe(self):
        s = load_settings(DJANGO_DEBUG="False", NUM_PROXIES="1", DJANGO_EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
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
            DJANGO_EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        )
        self.assertEqual(s["ALLOWED_HOSTS"], ["ebse-api.onrender.com", "localhost"])
        self.assertEqual(s["CSRF_TRUSTED_ORIGINS"], ["https://ebse-api.onrender.com"])
        self.assertEqual(s["CORS_ALLOWED_ORIGINS"], ["https://ebse.vercel.app"])
        self.assertTrue(s["SECURE_SSL_REDIRECT"])
        self.assertEqual(s["SECURE_HSTS_SECONDS"], 3600)
        self.assertEqual(s["MAIL_BACKEND"], "django.core.mail.backends.smtp.EmailBackend")
