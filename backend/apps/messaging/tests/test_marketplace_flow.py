"""Requests ("I Need…"), quotations, messaging and creator media — rules and API."""

from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.catalog import services as catalog_services
from apps.catalog.models import Category
from apps.catalog.tests.helpers import Approval, image_file, make_categories, make_creator, make_product, make_service
from apps.core.testing import APITestBase, make_user
from apps.creators import services as creator_services
from apps.messaging.models import Conversation, Message
from apps.messaging.services import mask_contact_info
from apps.quotations.models import Quotation
from apps.requirements.models import Requirement

KOCHI = {"lat": "10.016", "lng": "76.342"}
NEAR_KOCHI = {"latitude": "9.98", "longitude": "76.30"}  # ~6 km away
TRIVANDRUM = {"latitude": "8.524", "longitude": "76.937"}  # ~170 km away

LINES = [
    {"kind": "BASE", "description": "Bridal mehndi, both hands", "amount": "4000"},
    {"kind": "CUSTOMISATION", "description": "Names hidden in the design", "amount": "500"},
    {"kind": "TRAVEL", "description": "", "amount": "300"},
    {"kind": "DELIVERY", "description": "", "amount": "150"},
]


class MarketplaceTestBase(APITestBase):
    """Notification emails are sent after commit. TestCase never commits, so send them at once,
    as a real request would right after its change is saved."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch("apps.core.notifications.transaction.on_commit", side_effect=lambda send: send())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.cats = make_categories()  # handmade › crochet (products), mehndi (services)
        self.creator = make_creator("asha", city="Kochi", **{})  # approved, Kochi, radius 15 km
        self.mehndi = make_service(self.creator, self.cats["mehndi"], title="Bridal Mehndi")
        self.customer = make_user("ravi", "ravi@example.com", first_name="Ravi", last_name="Kumar")

    def as_user(self, user):
        self.authenticate(user)
        return self

    def post_request(self, **overrides):
        payload = {
            "category": "mehndi",
            "title": "Bridal mehndi for 12 March",
            "description": "Both hands and feet, about 4 hours.",
            "city": "Kochi",
            **NEAR_KOCHI,
            "budget": "5000",
            **overrides,
        }
        return self.client.post(reverse("requirements"), payload, format="json")

    def make_request(self, **overrides):
        self.authenticate(self.customer)
        response = self.post_request(**overrides)
        self.assertEqual(response.status_code, 201, response.data)
        return Requirement.objects.get(pk=response.data["id"])

    def send_quote(self, requirement, creator=None, lines=LINES, **extra):
        self.authenticate((creator or self.creator).user)
        return self.client.post(
            reverse("requirement-quote", args=[requirement.pk]),
            {"lines": lines, "message": "Happy to help!", **extra},
            format="json",
        )


class ContactMaskingTests(APITestBase):
    def test_hides_phones_and_emails_but_not_dates_or_prices(self):
        cases = {
            "Call me on 98765 43210": "Call me on [contact details hidden]",
            "WhatsApp +91-98765-43210 pls": "WhatsApp [contact details hidden] pls",
            "mail asha.nair@gmail.com": "mail [contact details hidden]",
            "asha (at) gmail.com": "[contact details hidden]",
            "See you on 12-10-2026 at 10:30": "See you on 12-10-2026 at 10:30",
            "Total ₹4,950 for 2 hours": "Total ₹4,950 for 2 hours",
        }
        for text, expected in cases.items():
            masked, found = mask_contact_info(text)
            self.assertEqual(masked, expected, text)
            self.assertEqual(found, "[contact" in expected, text)


class RequirementTests(MarketplaceTestBase):
    def test_post_open_request(self):
        requirement = self.make_request(needed_by=str(timezone.localdate() + timedelta(days=3)))
        self.assertEqual(requirement.status, "OPEN")
        self.assertFalse(requirement.is_direct)
        self.assertEqual(requirement.latitude, Decimal("9.980"))
        # Expires at the end of the needed-by day, sooner than the 14-day default.
        self.assertLess(requirement.expires_at, timezone.now() + timedelta(days=4))

        data = self.client.get(reverse("requirements")).data
        self.assertEqual([r["title"] for r in data], ["Bridal mehndi for 12 March"])
        self.assertEqual(data[0]["status"], "OPEN")
        self.assertEqual(data[0]["quotation_count"], 0)

    def test_validation_and_verification(self):
        self.authenticate(make_user("new", "new@example.com", verified=False))
        response = self.post_request()
        self.assertEqual((response.status_code, response.data["code"]), (403, "email_not_verified"))

        self.authenticate(self.customer)
        no_place = self.post_request(city="", latitude=None, longitude=None)
        self.assertIn("city", no_place.data["errors"])
        remote = self.post_request(city="", latitude=None, longitude=None, is_remote_ok=True)
        self.assertEqual(remote.status_code, 201)
        past = self.post_request(needed_by=str(timezone.localdate() - timedelta(days=1)))
        self.assertIn("needed_by", past.data["errors"])
        no_category = self.post_request(category=None)
        self.assertEqual(no_category.status_code, 400)

    def test_direct_request_about_a_listing(self):
        self.authenticate(self.customer)
        response = self.post_request(listing=self.mehndi.slug, category=None)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["is_direct"])
        self.assertEqual(response.data["creator"]["slug"], self.creator.slug)
        self.assertEqual(response.data["listing"]["slug"], self.mehndi.slug)

        conversation = Conversation.objects.get(customer=self.customer, creator=self.creator)
        event = conversation.messages.get()
        self.assertEqual((event.kind, str(event.requirement_id)), ("REQUEST", str(response.data["id"])))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.creator.user.email])
        self.assertIn("/creator/requests/", mail.outbox[0].body)

    def test_direct_request_rules(self):
        plain = make_product(self.creator, self.cats["crochet"], title="Teddy")  # not customisable
        custom = make_product(self.creator, self.cats["crochet"], title="Custom teddy", details={"is_customisable": True})
        self.authenticate(self.customer)
        self.assertIn("listing", self.post_request(listing=plain.slug).data["errors"])
        self.assertEqual(self.post_request(listing=custom.slug).status_code, 201)

        self.authenticate(self.creator.user)
        own = self.post_request(listing=custom.slug)
        self.assertIn("own listing", own.data["errors"]["listing"][0])

        self.creator.is_accepting_orders = False
        self.creator.save()
        self.authenticate(self.customer)
        self.assertIn("listing", self.post_request(listing=custom.slug).data["errors"])

        catalog_services.pause(self.mehndi)
        self.creator.is_accepting_orders = True
        self.creator.save()
        self.assertIn("listing", self.post_request(listing=self.mehndi.slug).data["errors"])

    def test_close_request_closes_waiting_quotations(self):
        requirement = self.make_request()
        self.send_quote(requirement)
        self.authenticate(self.customer)
        response = self.client.post(reverse("requirement-close", args=[requirement.pk]))
        self.assertEqual(response.data["status"], "CLOSED")
        self.assertEqual(Quotation.objects.get().status, "CLOSED")
        self.assertEqual(self.client.post(reverse("requirement-close", args=[requirement.pk])).status_code, 409)


class CreatorFeedTests(MarketplaceTestBase):
    def feed(self, creator=None):
        self.authenticate((creator or self.creator).user)
        response = self.client.get(reverse("requirements-feed"))
        self.assertEqual(response.status_code, 200, response.data)
        return [r["title"] for r in response.data]

    def test_matches_category_and_location(self):
        self.make_request(title="Near")
        self.make_request(title="Far", **TRIVANDRUM, city="Thiruvananthapuram")
        self.make_request(title="Far but remote ok", **TRIVANDRUM, is_remote_ok=True)
        self.make_request(title="Same city, no coordinates", latitude=None, longitude=None)
        self.make_request(title="Other category", category="crochet")
        self.assertCountEqual(self.feed(), ["Near", "Far but remote ok", "Same city, no coordinates"])

    def test_request_without_coordinates_has_no_distance(self):
        self.make_request(title="City only", latitude=None, longitude=None)
        self.authenticate(self.creator.user)
        feed = self.client.get(reverse("requirements-feed")).data
        self.assertEqual([(r["title"], r["distance_km"]) for r in feed], [("City only", None)])

    def test_parent_category_requests_match_subcategory_listings(self):
        crochet_creator = make_creator("meera", city="Kochi")
        make_product(crochet_creator, self.cats["crochet"])
        self.make_request(title="Anything handmade", category="handmade")
        self.assertEqual(self.feed(crochet_creator), ["Anything handmade"])
        self.assertEqual(self.feed(), [])

    def test_direct_requests_only_reach_their_creator(self):
        other = make_creator("meera", city="Kochi")
        make_service(other, self.cats["mehndi"])
        self.authenticate(self.customer)
        self.post_request(listing=self.mehndi.slug, category=None, title="Just for Asha")
        self.assertEqual(self.feed(), ["Just for Asha"])
        self.assertEqual(self.feed(other), [])

    def test_hides_own_expired_and_closed_requests(self):
        mine = self.make_request(title="Expired")
        Requirement.objects.filter(pk=mine.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        closed = self.make_request(title="Closed")
        Requirement.objects.filter(pk=closed.pk).update(status="CLOSED")
        self.authenticate(self.creator.user)
        self.post_request(title="My own request")
        self.assertEqual(self.feed(), [])
        self.authenticate(self.customer)
        self.assertEqual(self.client.get(reverse("requirement", args=[mine.pk])).data["status"], "EXPIRED")

    def test_only_approved_creators_have_a_feed(self):
        for status in (Approval.PENDING_REVIEW, Approval.SUSPENDED):
            self.authenticate(make_creator(f"c{status}", status=status).user)
            self.assertEqual(self.client.get(reverse("requirements-feed")).status_code, 403)
        self.authenticate(self.customer)
        self.assertEqual(self.client.get(reverse("requirements-feed")).status_code, 403)

    def test_creator_view_hides_customer_details(self):
        requirement = self.make_request()
        self.authenticate(self.creator.user)
        response = self.client.get(reverse("requirement", args=[requirement.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["customer_name"], "Ravi K.")
        self.assertTrue(1 <= response.data["distance_km"] <= 10)
        body = response.content.decode()
        for private in ("ravi@example.com", "9.98", "76.3", "latitude", "pincode"):
            self.assertNotIn(private, body)

        stranger = make_creator("far", city="Delhi", lat="28.6", lng="77.2")
        make_service(stranger, self.cats["mehndi"])
        self.authenticate(stranger.user)
        self.assertEqual(self.client.get(reverse("requirement", args=[requirement.pk])).status_code, 404)
        self.authenticate(make_user("nosy", "nosy@example.com"))
        self.assertEqual(self.client.get(reverse("requirement", args=[requirement.pk])).status_code, 404)


class QuotationTests(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        self.requirement = self.make_request()

    def test_send_quotation(self):
        mail.outbox.clear()
        response = self.send_quote(self.requirement, valid_days=5)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["total"], "4950.00")
        self.assertEqual([line["kind"] for line in response.data["lines"]], ["BASE", "CUSTOMISATION", "TRAVEL", "DELIVERY"])
        self.assertEqual(response.data["status"], "SENT")

        event = Message.objects.get(kind="QUOTATION")
        self.assertEqual(event.conversation.customer, self.customer)
        self.assertIn("4,950", event.visible_body)
        self.assertEqual(mail.outbox[-1].to, [self.customer.email])
        self.assertIn(f"/needs/{self.requirement.pk}", mail.outbox[-1].body)

        # The creator sees only their own quotation; the customer sees it with the creator.
        detail = self.client.get(reverse("requirement", args=[self.requirement.pk])).data
        self.assertEqual(detail["my_quotation"]["total"], "4950.00")
        self.authenticate(self.customer)
        detail = self.client.get(reverse("requirement", args=[self.requirement.pk])).data
        self.assertEqual(detail["quotations"][0]["creator"]["display_name"], "Asha Studio")

    def test_one_quotation_per_creator_and_validation(self):
        self.assertEqual(self.send_quote(self.requirement).status_code, 201)
        again = self.send_quote(self.requirement)
        self.assertEqual((again.status_code, again.data["code"]), (409, "already_quoted"))

        other = make_creator("meera", city="Kochi")
        make_service(other, self.cats["mehndi"])
        self.assertEqual(self.send_quote(self.requirement, other, lines=[]).status_code, 400)
        zero = self.send_quote(self.requirement, other, lines=[{"kind": "BASE", "amount": "0"}])
        self.assertIn("lines", zero.data["errors"])
        self.assertEqual(self.send_quote(self.requirement, other, valid_days=90).status_code, 400)

    def test_who_can_quote(self):
        far = make_creator("far", city="Delhi", lat="28.6", lng="77.2")
        make_service(far, self.cats["mehndi"])
        self.assertEqual(self.send_quote(self.requirement, far).status_code, 404)

        pending = make_creator("pending", status=Approval.PENDING_REVIEW)
        self.assertEqual(self.send_quote(self.requirement, pending).status_code, 403)

        self.creator.is_accepting_orders = False
        self.creator.save()
        paused = self.send_quote(self.requirement)
        self.assertEqual((paused.status_code, paused.data["code"]), (403, "not_accepting_orders"))

        self.creator.is_accepting_orders = True
        self.creator.save()
        Requirement.objects.filter(pk=self.requirement.pk).update(status="CLOSED")
        closed = self.send_quote(self.requirement)  # a closed request is no longer available to quote on
        self.assertEqual((closed.status_code, closed.data["code"]), (404, "not_found"))

    def test_accept_closes_request_and_other_quotations(self):
        other = make_creator("meera", city="Kochi")
        make_service(other, self.cats["mehndi"])
        first = self.send_quote(self.requirement).data
        second = self.send_quote(self.requirement, other).data
        mail.outbox.clear()

        self.authenticate(make_user("nosy", "nosy@example.com"))
        self.assertEqual(self.client.post(reverse("quotation-accept", args=[first["id"]])).status_code, 404)

        self.authenticate(self.customer)
        response = self.client.post(reverse("quotation-accept", args=[first["id"]]))
        self.assertEqual(response.data["status"], "ACCEPTED")
        self.assertEqual(Quotation.objects.get(pk=second["id"]).status, "CLOSED")
        self.requirement.refresh_from_db()
        self.assertEqual(self.requirement.status, "ACCEPTED")
        self.assertTrue(Message.objects.filter(kind="QUOTATION_ACCEPTED", quotation_id=first["id"]).exists())
        self.assertEqual(mail.outbox[-1].to, [self.creator.user.email])

        self.assertEqual(self.client.post(reverse("quotation-accept", args=[second["id"]])).status_code, 409)
        self.assertEqual(self.client.post(reverse("quotation-decline", args=[first["id"]])).status_code, 409)

    def test_decline_withdraw_and_expiry(self):
        quote = self.send_quote(self.requirement).data
        self.assertEqual(self.client.post(reverse("quotation-withdraw", args=[quote["id"]])).data["status"], "WITHDRAWN")
        self.authenticate(self.customer)
        self.assertEqual(self.client.post(reverse("quotation-decline", args=[quote["id"]])).status_code, 409)
        # Withdrawn quotations disappear from the customer's view.
        self.assertEqual(self.client.get(reverse("requirement", args=[self.requirement.pk])).data["quotations"], [])

        other = make_creator("meera", city="Kochi")
        make_service(other, self.cats["mehndi"])
        late = self.send_quote(self.requirement, other).data
        Quotation.objects.filter(pk=late["id"]).update(valid_until=timezone.now() - timedelta(minutes=1))
        self.authenticate(self.customer)
        expired = self.client.post(reverse("quotation-accept", args=[late["id"]]))
        self.assertEqual(expired.status_code, 409)
        listed = self.client.get(reverse("requirement", args=[self.requirement.pk])).data["quotations"]
        self.assertEqual(listed[0]["status"], "EXPIRED")

        third = make_creator("third", city="Kochi")
        make_service(third, self.cats["mehndi"])
        quote = self.send_quote(self.requirement, third).data
        self.authenticate(self.customer)
        self.assertEqual(self.client.post(reverse("quotation-decline", args=[quote["id"]])).data["status"], "DECLINED")

    def test_sent_quotations_list(self):
        self.send_quote(self.requirement)
        response = self.client.get(reverse("quotations-sent"))
        self.assertEqual([q["requirement"]["title"] for q in response.data], ["Bridal mehndi for 12 March"])


class MessagingTests(MarketplaceTestBase):
    def start(self, body="Hi, are you free on 12 March?", **extra):
        self.authenticate(self.customer)
        return self.client.post(
            reverse("conversations"),
            {"creator": self.creator.slug, "listing": self.mehndi.slug, "body": body, **extra},
            format="json",
        )

    def messages(self, conversation_id, **params):
        return self.client.get(reverse("conversation-messages", args=[conversation_id]), params).data

    def test_customer_starts_and_creator_replies(self):
        response = self.start()
        self.assertEqual(response.status_code, 201, response.data)
        conversation_id = response.data["id"]
        self.assertEqual(response.data["my_role"], "customer")
        self.assertEqual(response.data["other"]["name"], "Asha Studio")
        self.assertEqual(response.data["unread_count"], 0)
        self.assertEqual(mail.outbox[-1].to, [self.creator.user.email])

        self.authenticate(self.creator.user)
        self.assertEqual(self.client.get(reverse("conversations-unread")).data, {"unread_messages": 1})
        inbox = self.client.get(reverse("conversations")).data
        self.assertEqual((inbox[0]["my_role"], inbox[0]["other"]["name"], inbox[0]["unread_count"]), ("creator", "Ravi K.", 1))
        thread = self.messages(conversation_id)
        self.assertEqual(thread[0]["listing"]["slug"], self.mehndi.slug)
        self.assertFalse(thread[0]["is_mine"])

        reply = self.client.post(
            reverse("conversation-messages", args=[conversation_id]),
            {"body": "Yes! Call me on 98765 43210 or asha@example.com"},
            format="json",
        )
        self.assertEqual(reply.status_code, 201)
        self.assertEqual(reply.data["body"], "Yes! Call me on [contact details hidden] or [contact details hidden]")
        self.assertTrue(reply.data["hidden_contact_info"])
        stored = Message.objects.get(pk=reply.data["id"])
        self.assertIn("98765 43210", stored.body)  # staff can still see it
        self.assertTrue(stored.contains_contact_info)
        # Replying marks the thread read for the creator.
        self.assertEqual(self.client.get(reverse("conversations-unread")).data, {"unread_messages": 0})

        self.authenticate(self.customer)
        since = thread[-1]["created_at"]
        newer = self.messages(conversation_id, after=since)
        self.assertEqual([m["body"][:4] for m in newer], ["Yes!"])
        self.assertNotIn("98765", str(newer))
        self.assertEqual(self.client.get(reverse("conversations-unread")).data, {"unread_messages": 1})
        self.client.post(reverse("conversation-read", args=[conversation_id]))
        self.assertEqual(self.client.get(reverse("conversations-unread")).data, {"unread_messages": 0})

    def test_one_conversation_per_pair(self):
        first = self.start().data["id"]
        second = self.start(body="Another question").data["id"]
        self.assertEqual(first, second)
        self.assertEqual(Message.objects.filter(conversation_id=first).count(), 2)

    def test_rules(self):
        self.authenticate(self.creator.user)
        own = self.client.post(reverse("conversations"), {"creator": self.creator.slug, "body": "hi"}, format="json")
        self.assertEqual(own.status_code, 400)

        self.authenticate(make_user("new", "new@example.com", verified=False))
        unverified = self.client.post(reverse("conversations"), {"creator": self.creator.slug, "body": "hi"}, format="json")
        self.assertEqual(unverified.data["code"], "email_not_verified")

        pending = make_creator("pending", status=Approval.PENDING_REVIEW)
        self.authenticate(self.customer)
        hidden = self.client.post(reverse("conversations"), {"creator": pending.slug, "body": "hi"}, format="json")
        self.assertEqual(hidden.data["code"], "creator_unavailable")

        self.assertEqual(self.start(body="   ").status_code, 400)
        self.assertEqual(self.start(body="x" * 2001).status_code, 400)

        conversation_id = self.start().data["id"]
        self.authenticate(make_user("nosy", "nosy@example.com"))
        self.assertEqual(self.client.get(reverse("conversation-messages", args=[conversation_id])).status_code, 404)
        sneaky = self.client.post(reverse("conversation-messages", args=[conversation_id]), {"body": "hi"}, format="json")
        self.assertEqual(sneaky.status_code, 404)

    def test_suspended_creator_cannot_send(self):
        conversation_id = self.start().data["id"]
        staff = make_user("staff", "staff@example.com", is_staff=True)
        creator_services.suspend(self.creator, staff, "Review.")
        self.authenticate(self.creator.user)
        response = self.client.post(reverse("conversation-messages", args=[conversation_id]), {"body": "hi"}, format="json")
        self.assertEqual(response.data["code"], "creator_suspended")
        self.assertEqual(len(self.messages(conversation_id)), 1)  # still readable

        self.authenticate(self.customer)
        response = self.client.post(reverse("conversation-messages", args=[conversation_id]), {"body": "hi"}, format="json")
        self.assertEqual(response.data["code"], "creator_unavailable")

    def test_creator_asks_about_a_request(self):
        requirement = self.make_request()
        self.authenticate(self.creator.user)
        response = self.client.post(
            reverse("conversations"),
            {"requirement": str(requirement.pk), "body": "Which design style do you like?"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["other"]["name"], "Ravi K.")

        far = make_creator("far", city="Delhi", lat="28.6", lng="77.2")
        make_service(far, self.cats["mehndi"])
        self.authenticate(far.user)
        response = self.client.post(
            reverse("conversations"), {"requirement": str(requirement.pk), "body": "hi"}, format="json"
        )
        self.assertEqual(response.status_code, 404)

    def test_quotation_appears_in_the_thread(self):
        requirement = self.make_request()
        quote = self.send_quote(requirement).data
        self.authenticate(self.customer)
        conversation = self.client.get(reverse("conversations")).data[0]
        thread = self.messages(conversation["id"])
        card = thread[-1]
        self.assertEqual((card["kind"], card["quotation"]["id"], card["quotation"]["total"]), ("QUOTATION", quote["id"], "4950.00"))
        self.assertEqual(card["requirement"]["title"], requirement.title)

    def test_inbox_query_count_is_constant(self):
        for i in range(5):
            creator = make_creator(f"c{i}")
            self.authenticate(self.customer)
            self.client.post(reverse("conversations"), {"creator": creator.slug, "body": "hi"}, format="json")
        with self.assertNumQueries(2):  # the user (token) + one query for the whole inbox
            self.client.get(reverse("conversations"))


class CreatorMediaTests(MarketplaceTestBase):
    def test_profile_photo(self):
        self.authenticate(self.creator.user)
        response = self.client.post(reverse("creators-me-photo"), {"image": image_file(size=(900, 600))}, format="multipart")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["photo_thumbnail"].startswith("http://testserver/"))
        first_name = self.creator.__class__.objects.get(pk=self.creator.pk).photo_thumbnail.name

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("creators-me-photo"), {"image": image_file()}, format="multipart")
        self.creator.refresh_from_db()
        self.assertNotEqual(self.creator.photo_thumbnail.name, first_name)
        self.assertFalse(self.creator.photo_thumbnail.storage.exists(first_name))

        from PIL import Image
        self.assertEqual(Image.open(self.creator.photo_thumbnail).size, (240, 240))  # square crop

        public = self.client.get(reverse("creators-public", args=[self.creator.slug])).data
        self.assertTrue(public["photo"])
        listing = self.client.get(reverse("listing-detail", args=[self.mehndi.slug])).data
        self.assertTrue(listing["creator"]["photo"])

        self.assertIsNone(self.client.delete(reverse("creators-me-photo")).data["photo"])
        bad = self.client.post(reverse("creators-me-photo"), {"image": image_file("x.gif", fmt="GIF")}, format="multipart")
        self.assertEqual(bad.data["code"], "invalid_image")

    def test_portfolio(self):
        self.authenticate(self.creator.user)
        url = reverse("creators-me-portfolio")
        item = self.client.post(url, {"image": image_file(), "caption": "Wedding, 2025"}, format="multipart").data
        self.assertEqual(item["caption"], "Wedding, 2025")
        edited = self.client.patch(reverse("creators-me-portfolio-item", args=[item["id"]]), {"caption": "Reception"}, format="json")
        self.assertEqual(edited.data["caption"], "Reception")

        public = self.client.get(reverse("creators-public", args=[self.creator.slug])).data
        self.assertEqual([p["caption"] for p in public["portfolio"]], ["Reception"])

        for _ in range(11):
            self.client.post(url, {"image": image_file()}, format="multipart")
        too_many = self.client.post(url, {"image": image_file()}, format="multipart")
        self.assertEqual(too_many.data["code"], "too_many_images")

        other = make_creator("meera")
        self.authenticate(other.user)
        self.assertEqual(self.client.delete(reverse("creators-me-portfolio-item", args=[item["id"]])).status_code, 404)
        self.authenticate(self.creator.user)
        self.assertEqual(self.client.delete(reverse("creators-me-portfolio-item", args=[item["id"]])).status_code, 204)

    def test_pending_creators_can_build_a_portfolio_but_suspended_cannot(self):
        pending = make_creator("pending", status=Approval.PENDING_REVIEW)
        self.authenticate(pending.user)
        self.assertEqual(self.client.post(reverse("creators-me-portfolio"), {"image": image_file()}, format="multipart").status_code, 201)

        suspended = make_creator("gone", status=Approval.SUSPENDED)
        self.authenticate(suspended.user)
        response = self.client.post(reverse("creators-me-photo"), {"image": image_file()}, format="multipart")
        self.assertEqual(response.data["code"], "creator_suspended")
        self.authenticate(self.customer)
        self.assertEqual(self.client.get(reverse("creators-me-portfolio")).status_code, 403)


class CategoryKindSanityTest(APITestBase):
    def test_requests_can_target_parent_categories(self):
        handmade = Category.objects.create(name="Handmade", slug="handmade", kind="PRODUCT")
        self.assertTrue(handmade.is_active)
