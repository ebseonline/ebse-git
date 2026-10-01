"""Shared helpers for API tests."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

PASSWORD = "Ebse-test-pass-42"


def make_user(username="asha", email="asha@example.com", *, password=PASSWORD, verified=True, **extra):
    extra.setdefault("first_name", "Asha")
    extra.setdefault("last_name", "Nair")
    return get_user_model().objects.create_user(
        username=username,
        email=email,
        password=password,
        is_email_verified=verified,
        **extra,
    )


class APITestBase(APITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()  # throttle counters live in the cache

    def authenticate(self, user):
        token = RefreshToken.for_user(user).access_token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def logout_client(self):
        self.client.credentials()
