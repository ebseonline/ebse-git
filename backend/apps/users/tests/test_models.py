import io

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.core.testing import make_user

User = get_user_model()


class UserModelTests(TestCase):
    def test_email_stored_lowercase_and_username_case_kept(self):
        user = make_user(username="  Asha.N ", email="  Asha.Nair@Example.COM ")
        self.assertEqual(user.username, "Asha.N")
        self.assertEqual(user.email, "asha.nair@example.com")

    def test_username_unique_ignoring_case(self):
        make_user(username="asha", email="one@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_user(username="ASHA", email="two@example.com")

    def test_email_unique_ignoring_case_at_db_level(self):
        make_user(username="one", email="asha@example.com")
        other = make_user(username="two", email="other@example.com")
        # .update() skips save()'s normalisation, so only the DB constraint can catch this.
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=other.pk).update(email="ASHA@example.com")

    def test_username_rules(self):
        for bad in ("ab", "has space", "a@b", "x" * 31, "emoji😀"):
            user = User(username=bad, email="x@example.com", first_name="A", last_name="B")
            user.set_password("Ebse-test-pass-42")
            with self.assertRaises(ValidationError, msg=bad):
                user.full_clean()
        for good in ("abc", "asha.nair", "asha_nair-2"):
            User(username=good, email=f"{good}@example.com", first_name="A", last_name="B", password="x").full_clean()

    def test_full_clean_reports_case_insensitive_duplicate(self):
        make_user(username="asha", email="asha@example.com")
        clash = User(username="Asha", email="other@example.com", first_name="A", last_name="B", password="x")
        with self.assertRaises(ValidationError) as ctx:
            clash.full_clean()
        self.assertIn("already exists", str(ctx.exception))

    def test_create_superuser(self):
        admin = User.objects.create_superuser("root", "Root@Example.com", "Ebse-test-pass-42")
        self.assertTrue(admin.is_staff and admin.is_superuser)
        self.assertEqual(admin.email, "root@example.com")

    def test_natural_key_lookup_is_case_insensitive(self):
        user = make_user(username="Asha")
        self.assertEqual(User.objects.get_by_natural_key("asha"), user)

    def test_uniqueness_check_command(self):
        make_user()
        out = io.StringIO()
        call_command("check_user_uniqueness", stdout=out)
        self.assertIn("OK", out.getvalue())
