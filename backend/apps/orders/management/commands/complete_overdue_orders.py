from django.core.management.base import BaseCommand

from apps.orders.models import AUTO_COMPLETE_DAYS
from apps.orders.services import complete_overdue


class Command(BaseCommand):
    help = f"Complete delivered orders the customer hasn't confirmed within {AUTO_COMPLETE_DAYS} days."

    def handle(self, *args, **options):
        count = complete_overdue()
        self.stdout.write(f"Completed {count} overdue order(s).")
