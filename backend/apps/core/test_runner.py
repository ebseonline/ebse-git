from django.conf import settings
from django.test.runner import DiscoverRunner
from django.test.utils import override_settings


class EBSETestRunner(DiscoverRunner):
    """Test-only tweaks. Never affects running servers."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        # The production hasher (PBKDF2, 1.5M iterations) makes every test user take ~1s.
        settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
        # Uploaded files stay in memory: tests never write to disk or to a real bucket.
        self._storage_override = override_settings(
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            }
        )
        self._storage_override.enable()

    def teardown_test_environment(self, **kwargs):
        self._storage_override.disable()
        super().teardown_test_environment(**kwargs)
