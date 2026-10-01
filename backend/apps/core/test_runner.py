from django.conf import settings
from django.test.runner import DiscoverRunner


class EBSETestRunner(DiscoverRunner):
    """Test-only tweaks. Never affects running servers."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        # The production hasher (PBKDF2, 1.5M iterations) makes every test user take ~1s.
        settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
