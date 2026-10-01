from types import SimpleNamespace

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.testing import make_user

User = get_user_model()


class UserAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("root", "root@example.com", "Ebse-test-pass-42")
        self.client.force_login(self.admin)

    def test_changelist_and_search(self):
        make_user()
        response = self.client.get(reverse("admin:users_user_changelist"), {"q": "asha"})
        self.assertContains(response, "asha@example.com")

    def test_mark_email_verified_action(self):
        user = make_user(verified=False)
        self.client.post(
            reverse("admin:users_user_changelist"),
            {"action": "mark_email_verified", "_selected_action": [user.pk]},
        )
        user.refresh_from_db()
        self.assertTrue(user.is_email_verified)

    def test_add_user_requires_email(self):
        response = self.client.post(
            reverse("admin:users_user_add"),
            {"username": "ravi", "password1": "Ebse-test-pass-42", "password2": "Ebse-test-pass-42"},
        )
        self.assertFalse(User.objects.filter(username="ravi").exists())
        self.assertContains(response, "This field is required")

    def test_deactivating_user_revokes_refresh_tokens(self):
        user = make_user()
        RefreshToken.for_user(user)
        model_admin = admin.site._registry[User]
        request = RequestFactory().post("/")
        request.user = self.admin

        user.is_active = False
        model_admin.save_model(request, user, SimpleNamespace(changed_data=["is_active"]), change=True)

        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertEqual(BlacklistedToken.objects.filter(token__user=user).count(), 1)

    def test_other_edits_keep_tokens(self):
        user = make_user()
        RefreshToken.for_user(user)
        model_admin = admin.site._registry[User]
        request = RequestFactory().post("/")
        request.user = self.admin
        model_admin.save_model(request, user, SimpleNamespace(changed_data=["first_name"]), change=True)
        self.assertFalse(BlacklistedToken.objects.exists())
