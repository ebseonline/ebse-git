"""Load the approved category list. Safe to run repeatedly.

    python manage.py seed_categories --dry-run   # show what would change, write nothing
    python manage.py seed_categories             # create missing categories
    python manage.py seed_categories --update    # also reset name/kind/order/featured to the list

Existing categories are matched by slug. Without --update they are left exactly as they are,
so changes made in the Django admin are never overwritten. Nothing is ever deleted.
"""

from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.utils.text import slugify

from apps.catalog.category_seed import CATEGORIES
from apps.catalog.models import Category


class Command(BaseCommand):
    help = "Create (and optionally update) the approved EBSE categories. Idempotent."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report changes without writing.")
        parser.add_argument("--update", action="store_true", help="Reset existing categories to the approved list.")

    def handle(self, *args, dry_run, update, **options):
        db = connection.settings_dict
        self.stdout.write(f"Database: {db.get('NAME')} on {db.get('HOST') or 'localhost'}")
        self.created = self.updated = self.unchanged = 0

        with transaction.atomic():
            for position, (name, kind, featured, children) in enumerate(CATEGORIES):
                parent = self._sync(name, kind, None, position, featured, update)
                for child_position, child_name in enumerate(children):
                    self._sync(child_name, kind, parent, child_position, False, update)
            if dry_run:
                transaction.set_rollback(True)

        counts = f"{self.created} new, {self.updated} updated, {self.unchanged} unchanged"
        if dry_run:
            self.stdout.write(self.style.WARNING(f"DRY RUN: nothing was written. Would be: {counts}."))
        else:
            self.stdout.write(self.style.SUCCESS(f"Done: {counts}."))

    def _sync(self, name, kind, parent, sort_order, featured, update):
        slug = slugify(name)
        wanted = {"name": name, "kind": kind, "parent": parent, "sort_order": sort_order, "is_featured": featured}
        category = Category.objects.filter(slug=slug).first()

        if category is None:
            self.created += 1
            self.stdout.write(f"  + {parent.name + ' > ' if parent else ''}{name}")
            return Category.objects.create(slug=slug, **wanted)

        changed = [field for field, value in wanted.items() if getattr(category, field) != value]
        if changed and update:
            for field in changed:
                setattr(category, field, wanted[field])
            category.save()
            self.updated += 1
            self.stdout.write(f"  ~ {name} ({', '.join(changed)})")
        else:
            self.unchanged += 1
            if changed:
                self.stdout.write(f"  = {name} differs ({', '.join(changed)}); kept as is (use --update to reset)")
        return category
