from decimal import Decimal

from django.db import migrations

# Owner decision (2026-12-10): ₹10 per order to start with. Staff change it in Django Admin.
INITIAL_FEE = Decimal("10.00")


def add_initial_fee(apps, schema_editor):
    PlatformFee = apps.get_model("payments", "PlatformFee")
    if not PlatformFee.objects.exists():
        PlatformFee.objects.create(amount=INITIAL_FEE, note="Launch fee (owner decision 2026-12-10)")


class Migration(migrations.Migration):
    dependencies = [("payments", "0001_initial")]

    operations = [migrations.RunPython(add_initial_fee, migrations.RunPython.noop)]
