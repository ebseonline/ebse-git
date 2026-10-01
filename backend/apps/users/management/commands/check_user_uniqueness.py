"""Read-only pre-deploy check for migration users/0002.

Run before migrating an existing database:
    python manage.py check_user_uniqueness
Exits with status 1 if usernames/emails clash case-insensitively (the migration would fail).
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count
from django.db.models.functions import Lower

from apps.users.models import username_validator


class Command(BaseCommand):
    help = "Report users whose username/email clash case-insensitively, or whose username breaks the new rules."

    def handle(self, *args, **options):
        User = get_user_model()
        clashes = 0
        for field in ("username", "email"):
            duplicates = (
                User.objects.annotate(value=Lower(field))
                .values("value")
                .annotate(n=Count("id"))
                .filter(n__gt=1)
            )
            for row in duplicates:
                clashes += 1
                ids = list(User.objects.annotate(value=Lower(field)).filter(value=row["value"]).values_list("id", flat=True))
                self.stdout.write(self.style.ERROR(f"{field} clash ({row['n']} users): ids {ids}"))

        legacy = 0
        for user_id, username in User.objects.values_list("id", "username"):
            try:
                username_validator(username)
            except ValidationError:
                legacy += 1
                self.stdout.write(self.style.WARNING(f"username does not meet the new rules: user id {user_id}"))

        self.stdout.write(f"Checked {User.objects.count()} user(s).")
        if legacy:
            self.stdout.write("Legacy usernames keep working; the rules apply to new/edited usernames only.")
        if clashes:
            raise CommandError("Resolve the clashes above before running migration users/0002.")
        self.stdout.write(self.style.SUCCESS("OK: migration users/0002 can be applied."))
