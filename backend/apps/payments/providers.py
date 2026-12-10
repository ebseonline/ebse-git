"""Payment providers behind one small interface.

Only the test provider exists until EBSE chooses a real one (Razorpay or Cashfree are
candidates). A real provider would add a class here plus a webhook view; orders don't change.
"""

import secrets

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class PaymentProvider:
    name = ""
    is_test = False

    def start(self, payment):
        """Register the payment with the provider; returns its reference."""
        raise NotImplementedError

    def refund(self, payment):
        """Return the money to the customer; returns provider data to keep."""
        raise NotImplementedError


class MockProvider(PaymentProvider):
    """Test mode: no money moves. The customer chooses the outcome on the test payment page."""

    name = "mock"
    is_test = True

    def start(self, payment):
        return f"test_{secrets.token_hex(8)}"

    def refund(self, payment):
        return {"refund": "test", "reference": f"test_refund_{secrets.token_hex(6)}"}


PROVIDERS = {MockProvider.name: MockProvider}


def get_provider():
    name = getattr(settings, "PAYMENT_PROVIDER", "mock")
    try:
        return PROVIDERS[name]()
    except KeyError:
        raise ImproperlyConfigured(f"PAYMENT_PROVIDER must be one of: {', '.join(PROVIDERS)}.") from None
