from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.core.exceptions import DomainError, InvalidStatusTransition
from apps.core.testing import APITestBase, make_user
from apps.creators import services
from apps.creators.models import CreatorProfile

Status = CreatorProfile.ApprovalStatus
User = get_user_model()

COMPLETE_PROFILE = {
    "display_name": "Asha Crafts",
    "bio": "Handmade crochet gifts.",
    "area": "Kakkanad",
    "city": "Kochi",
    "pincode": "682030",
    "latitude": "10.0158873",
    "longitude": "76.3418867",
    "service_radius_km": 15,
    "offers_pickup": True,
}


def make_profile(user=None, status=Status.DRAFT, **fields):
    user = user or make_user()
    data = {**COMPLETE_PROFILE, **fields}
    profile = services.become_creator(user, **data)
    if status != Status.DRAFT:
        CreatorProfile.objects.filter(pk=profile.pk).update(approval_status=status)
        profile.refresh_from_db()
    return profile


class CreatorModelTests(TestCase):
    def test_coordinates_rounded_to_about_100m(self):
        profile = make_profile()
        self.assertEqual(profile.latitude, Decimal("10.016"))
        self.assertEqual(profile.longitude, Decimal("76.342"))

    def test_slug_unique_and_reserved(self):
        first = make_profile(display_name="Asha Crafts")
        second = make_profile(make_user("ravi", "ravi@example.com"), display_name="Asha Crafts")
        me = make_profile(make_user("meera", "meera@example.com"), display_name="Me")
        self.assertEqual(first.slug, "asha-crafts")
        self.assertEqual(second.slug, "asha-crafts-2")
        self.assertEqual(me.slug, "me-2")

    def test_slug_stable_after_rename(self):
        profile = make_profile()
        services.update_profile(profile, display_name="Asha Studio")
        self.assertEqual(profile.slug, "asha-crafts")


class CreatorServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("root", "root@example.com", "Ebse-test-pass-42")

    def test_become_creator_requires_verified_email_and_only_once(self):
        with self.assertRaises(DomainError) as ctx:
            services.become_creator(make_user("ravi", "ravi@example.com", verified=False), display_name="R")
        self.assertEqual(ctx.exception.code, "email_not_verified")

        profile = make_profile()
        self.assertEqual(profile.approval_status, Status.DRAFT)
        with self.assertRaises(DomainError) as ctx:
            services.become_creator(profile.user, display_name="Again")
        self.assertEqual(ctx.exception.code, "creator_profile_exists")

    def test_submit_requires_complete_profile(self):
        profile = services.become_creator(make_user(), display_name="Asha")
        with self.assertRaises(DomainError) as ctx:
            services.submit_for_review(profile)
        self.assertEqual(ctx.exception.code, "profile_incomplete")
        self.assertEqual(
            set(ctx.exception.errors),
            {"bio", "area", "city", "pincode", "latitude", "longitude", "service_radius_km", "fulfilment"},
        )

    def test_full_lifecycle(self):
        profile = make_profile()
        services.submit_for_review(profile)
        self.assertEqual(profile.approval_status, Status.PENDING_REVIEW)
        self.assertIsNotNone(profile.submitted_at)

        profile = services.reject(profile, self.admin, "Please add a clearer bio.")
        self.assertEqual(profile.approval_status, Status.REJECTED)
        self.assertEqual(profile.review_note, "Please add a clearer bio.")
        self.assertEqual(profile.reviewed_by, self.admin)

        services.update_profile(profile, bio="Better bio.")
        services.submit_for_review(profile)
        profile = services.approve(profile, self.admin)
        self.assertTrue(profile.is_verified)
        self.assertEqual(profile.review_note, "")

        profile = services.suspend(profile, self.admin, "Complaints under review.")
        self.assertEqual(profile.approval_status, Status.SUSPENDED)
        self.assertFalse(profile.is_verified)

        profile = services.reinstate(profile, self.admin)
        self.assertEqual(profile.approval_status, Status.APPROVED)

    def test_forbidden_transitions(self):
        cases = [
            (Status.DRAFT, lambda p: services.approve(p, self.admin)),
            (Status.DRAFT, lambda p: services.suspend(p, self.admin, "x")),
            (Status.PENDING_REVIEW, lambda p: services.submit_for_review(p)),
            (Status.APPROVED, lambda p: services.submit_for_review(p)),
            (Status.APPROVED, lambda p: services.approve(p, self.admin)),
            (Status.APPROVED, lambda p: services.reject(p, self.admin, "x")),
            (Status.REJECTED, lambda p: services.approve(p, self.admin)),
            (Status.SUSPENDED, lambda p: services.submit_for_review(p)),
            (Status.PENDING_REVIEW, lambda p: services.reinstate(p, self.admin)),
        ]
        for i, (start, action) in enumerate(cases):
            profile = make_profile(make_user(f"user{i}", f"user{i}@example.com"), status=start)
            with self.assertRaises(InvalidStatusTransition, msg=f"{start} case {i}"):
                action(profile)

    def test_reject_and_suspend_need_a_note(self):
        profile = make_profile(status=Status.PENDING_REVIEW)
        with self.assertRaises(DomainError) as ctx:
            services.reject(profile, self.admin, "   ")
        self.assertEqual(ctx.exception.code, "note_required")

    def test_edits_after_approval_keep_approval(self):
        profile = make_profile(status=Status.APPROVED)
        services.update_profile(profile, display_name="Asha Studio", bio="New", is_accepting_orders=False)
        profile.refresh_from_db()
        self.assertEqual(profile.approval_status, Status.APPROVED)
        self.assertEqual(profile.display_name, "Asha Studio")
        self.assertFalse(profile.is_accepting_orders)

    def test_suspended_profile_cannot_be_edited(self):
        profile = make_profile(status=Status.SUSPENDED)
        with self.assertRaises(DomainError) as ctx:
            services.update_profile(profile, bio="x")
        self.assertEqual(ctx.exception.code, "creator_suspended")

    def test_update_ignores_non_editable_fields(self):
        profile = make_profile()
        services.update_profile(profile, approval_status=Status.APPROVED, slug="hijack")
        profile.refresh_from_db()
        self.assertEqual(profile.approval_status, Status.DRAFT)
        self.assertEqual(profile.slug, "asha-crafts")


class MyCreatorProfileApiTests(APITestBase):
    url = reverse("creators-me")

    def setUp(self):
        super().setUp()
        self.user = make_user()
        self.authenticate(self.user)

    def test_become_creator(self):
        response = self.client.post(self.url, COMPLETE_PROFILE, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["approval_status"], "DRAFT")
        self.assertEqual(response.json()["latitude"], 10.016)
        self.assertFalse(response.data["is_verified"])

        me = self.client.get(reverse("users-me")).data
        self.assertTrue(me["is_creator"])
        self.assertEqual(me["creator_status"], "DRAFT")

        again = self.client.post(self.url, COMPLETE_PROFILE, format="json")
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.data["code"], "creator_profile_exists")

    def test_unverified_email_blocked(self):
        user = make_user("ravi", "ravi@example.com", verified=False)
        self.authenticate(user)
        response = self.client.post(self.url, COMPLETE_PROFILE, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "email_not_verified")

    def test_requires_login(self):
        self.logout_client()
        self.assertEqual(self.client.post(self.url, COMPLETE_PROFILE, format="json").status_code, 401)

    def test_get_without_profile(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "creator_required")

    def test_validation(self):
        response = self.client.post(
            self.url,
            {"display_name": "", "pincode": "012345", "latitude": "200", "service_radius_km": 500},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            set(response.data["errors"]), {"display_name", "pincode", "latitude", "service_radius_km"}
        )

    def test_patch_cannot_change_status(self):
        make_profile(self.user)
        response = self.client.patch(
            self.url, {"bio": "Updated", "approval_status": "APPROVED", "review_note": "x"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["bio"], "Updated")
        self.assertEqual(response.data["approval_status"], "DRAFT")
        self.assertEqual(response.data["review_note"], "")

    def test_toggle_accepting_orders(self):
        make_profile(self.user, status=Status.APPROVED)
        response = self.client.patch(self.url, {"is_accepting_orders": False}, format="json")
        self.assertFalse(response.data["is_accepting_orders"])

    def test_submit(self):
        make_profile(self.user)
        response = self.client.post(reverse("creators-me-submit"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["approval_status"], "PENDING_REVIEW")
        again = self.client.post(reverse("creators-me-submit"))
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.data["code"], "invalid_status_transition")

    def test_submit_incomplete(self):
        services.become_creator(self.user, display_name="Asha")
        response = self.client.post(reverse("creators-me-submit"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "profile_incomplete")
        self.assertIn("fulfilment", response.data["errors"])

    def test_suspended_patch(self):
        make_profile(self.user, status=Status.SUSPENDED)
        response = self.client.patch(self.url, {"bio": "x"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "creator_suspended")

    def test_users_only_see_their_own_profile(self):
        other = make_profile(make_user("ravi", "ravi@example.com"), display_name="Ravi Photo")
        make_profile(self.user)
        data = self.client.get(self.url).data
        self.assertEqual(data["display_name"], "Asha Crafts")
        self.client.patch(self.url, {"display_name": "Changed"}, format="json")
        other.refresh_from_db()
        self.assertEqual(other.display_name, "Ravi Photo")


class PublicCreatorProfileApiTests(APITestBase):
    def url(self, slug):
        return reverse("creators-public", args=[slug])

    def test_only_approved_profiles_are_public(self):
        for i, status in enumerate([Status.DRAFT, Status.PENDING_REVIEW, Status.REJECTED, Status.SUSPENDED]):
            profile = make_profile(make_user(f"u{i}", f"u{i}@example.com"), status=status, display_name=f"Creator {i}")
            response = self.client.get(self.url(profile.slug))
            self.assertEqual(response.status_code, 404, status)

    def test_public_output_has_no_private_fields(self):
        profile = make_profile(make_user(phone="9876543210"), status=Status.APPROVED)
        response = self.client.get(self.url(profile.slug))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_verified"])
        body = response.content.decode()
        for private in ("latitude", "longitude", "10.016", "76.342", "asha@example.com", "9876543210",
                        str(profile.user.pk), "review_note", "user"):
            self.assertNotIn(private, body)

    def test_inactive_user_hidden(self):
        profile = make_profile(status=Status.APPROVED)
        profile.user.is_active = False
        profile.user.save()
        self.assertEqual(self.client.get(self.url(profile.slug)).status_code, 404)

    def test_public_endpoint_ignores_bad_tokens(self):
        profile = make_profile(status=Status.APPROVED)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer garbage")
        self.assertEqual(self.client.get(self.url(profile.slug)).status_code, 200)


class CreatorAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("root", "root@example.com", "Ebse-test-pass-42")
        self.client.force_login(self.admin)
        self.changelist = reverse("admin:creators_creatorprofile_changelist")

    def run_action(self, action, profiles, **extra):
        data = {"action": action, "_selected_action": [p.pk for p in profiles], **extra}
        return self.client.post(self.changelist, data, follow=True)

    def test_pending_queue_filter(self):
        make_profile(status=Status.PENDING_REVIEW)
        response = self.client.get(self.changelist, {"approval_status__exact": "PENDING_REVIEW"})
        self.assertContains(response, "Asha Crafts")

    def test_approve_action(self):
        profile = make_profile(status=Status.PENDING_REVIEW)
        response = self.run_action("approve_profiles", [profile])
        self.assertContains(response, "1 profile(s) approved.")
        profile.refresh_from_db()
        self.assertEqual(profile.approval_status, Status.APPROVED)
        self.assertEqual(profile.reviewed_by, self.admin)

    def test_approve_action_reports_invalid_transitions(self):
        draft = make_profile()
        response = self.run_action("approve_profiles", [draft])
        self.assertContains(response, "Asha Crafts: Can")
        draft.refresh_from_db()
        self.assertEqual(draft.approval_status, Status.DRAFT)

    def test_reject_action_asks_for_note_then_applies(self):
        profile = make_profile(status=Status.PENDING_REVIEW)
        page = self.run_action("reject_profiles", [profile])
        self.assertContains(page, "Reject creator profiles")
        profile.refresh_from_db()
        self.assertEqual(profile.approval_status, Status.PENDING_REVIEW)

        empty = self.run_action("reject_profiles", [profile], apply="1", note="")
        self.assertContains(empty, "This field is required")

        self.run_action("reject_profiles", [profile], apply="1", note="Add photos of your work.")
        profile.refresh_from_db()
        self.assertEqual(profile.approval_status, Status.REJECTED)
        self.assertEqual(profile.review_note, "Add photos of your work.")

    def test_suspend_and_reinstate_actions(self):
        profile = make_profile(status=Status.APPROVED)
        self.run_action("suspend_profiles", [profile], apply="1", note="Under investigation.")
        profile.refresh_from_db()
        self.assertEqual(profile.approval_status, Status.SUSPENDED)
        self.run_action("reinstate_profiles", [profile])
        profile.refresh_from_db()
        self.assertEqual(profile.approval_status, Status.APPROVED)

    def test_status_not_editable_in_form_and_no_add(self):
        profile = make_profile()
        response = self.client.get(reverse("admin:creators_creatorprofile_change", args=[profile.pk]))
        self.assertNotIn("approval_status", response.context["adminform"].form.fields)
        self.assertEqual(self.client.get(reverse("admin:creators_creatorprofile_add")).status_code, 403)
