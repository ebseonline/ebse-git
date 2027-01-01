import io
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from apps.catalog import services
from apps.catalog.category_seed import CATEGORIES
from apps.catalog.models import Category, Listing, ListingImage
from apps.core.exceptions import DomainError, InvalidStatusTransition
from apps.core.testing import APITestBase, make_user
from apps.creators import services as creator_services

from .helpers import Approval, image_file, make_categories, make_creator, make_product, make_service

Status = Listing.Status
User = get_user_model()


# Categories -----------------------------------------------------------------------------------

class CategoryTests(APITestBase):
    def test_tree_rules(self):
        cats = make_categories()
        too_deep = Category(name="Tiny", slug="tiny", kind="PRODUCT", parent=cats["crochet"])
        with self.assertRaises(ValidationError):
            too_deep.full_clean()
        wrong_kind = Category(name="Lessons", slug="lessons", kind="SERVICE", parent=cats["handmade"])
        with self.assertRaises(ValidationError):
            wrong_kind.full_clean()

    def test_public_tree_hides_inactive(self):
        cats = make_categories()
        Category.objects.create(name="Hidden", slug="hidden", kind="PRODUCT", is_active=False)
        Category.objects.create(name="Old", slug="old", kind="PRODUCT", parent=cats["handmade"], is_active=False)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer garbage")  # public even with a bad token
        response = self.client.get(reverse("categories"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([c["slug"] for c in response.data], ["handmade", "mehndi"])
        self.assertEqual(response.data[0]["children"], [{"name": "Crochet", "slug": "crochet", "kind": "PRODUCT"}])
        self.assertTrue(response.data[0]["is_featured"])

    def add(self, name, listing_type="PRODUCT"):
        return self.client.post(reverse("my-categories"), {"name": name, "listing_type": listing_type})

    def test_creator_adds_a_missing_category(self):
        make_categories()
        creator = make_creator()
        self.authenticate(creator.user)
        response = self.add("  Resin   Art ")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data, {"name": "Resin Art", "slug": "resin-art", "kind": "PRODUCT"})
        self.assertEqual(Category.objects.get(slug="resin-art").created_by, creator)
        self.assertIn("resin-art", [c["slug"] for c in self.client.get(reverse("categories")).data])  # live at once
        make_product(creator, Category.objects.get(slug="resin-art"))

        # The same name is reused, not duplicated; subcategories count too.
        self.assertEqual((self.add("resin art").status_code, self.add("CROCHET").data["slug"]), (200, "crochet"))
        self.assertEqual(Category.objects.filter(name__iexact="resin art").count(), 1)
        # A service category may share a product category's name.
        self.assertEqual(self.add("Resin Art", "SERVICE").data["slug"], "resin-art-2")

    def test_creator_category_is_refused(self):
        make_categories()
        Category.objects.create(name="Banned", slug="banned", kind="PRODUCT", is_active=False)
        self.authenticate(make_creator().user)
        for bad in ("", "ab", "12345", "call 98765 43210", "me@example.com", "www.example.com", "x" * 51,
                    "banned", "Handmade"):
            response = self.add(bad)
            self.assertEqual(response.status_code, 400, bad)
            self.assertIn("name", response.data["errors"], bad)
        self.assertEqual(Category.objects.count(), 4)

    def test_only_approved_creators_add_categories(self):
        self.assertEqual(self.add("Pottery").status_code, 401)
        self.authenticate(make_creator("pending", status=Approval.PENDING_REVIEW).user)
        self.assertEqual(self.add("Pottery").status_code, 403)
        self.assertFalse(Category.objects.exists())

    def test_seed_is_idempotent_and_respects_admin_edits(self):
        out = io.StringIO()
        call_command("seed_categories", "--dry-run", stdout=out)
        self.assertEqual(Category.objects.count(), 0)
        self.assertIn("DRY RUN", out.getvalue())

        call_command("seed_categories", stdout=io.StringIO())
        total = len(CATEGORIES) + sum(len(children) for *_, children in CATEGORIES)
        self.assertEqual(Category.objects.count(), total)
        self.assertEqual(
            list(Category.objects.filter(is_featured=True).values_list("name", flat=True)),
            ["Gift Hampers", "Handmade", "Home Bakers", "Photography & Videography", "Mehndi", "Paintings & Artwork"],
        )
        furniture = Category.objects.get(slug="furniture-work")
        self.assertEqual(furniture.parent.name, "Repairs & Home Services")
        self.assertEqual(furniture.kind, "SERVICE")
        self.assertEqual(Category.objects.get(slug="app-development").parent.name, "Software & Websites")

        Category.objects.filter(slug="mehndi").update(is_featured=False)  # an admin edit
        call_command("seed_categories", stdout=io.StringIO())
        self.assertEqual(Category.objects.count(), total)
        self.assertFalse(Category.objects.get(slug="mehndi").is_featured)

        call_command("seed_categories", "--update", stdout=io.StringIO())
        self.assertTrue(Category.objects.get(slug="mehndi").is_featured)


# Business rules -------------------------------------------------------------------------------

class ListingServiceTests(TestCase):
    def setUp(self):
        self.cats = make_categories()
        self.creator = make_creator()

    def test_only_approved_creators_can_create(self):
        for i, status in enumerate([Approval.DRAFT, Approval.PENDING_REVIEW, Approval.REJECTED, Approval.SUSPENDED]):
            creator = make_creator(f"user{i}", status=status)
            with self.assertRaises(DomainError) as ctx:
                make_product(creator, self.cats["crochet"], publish=False)
            self.assertEqual(ctx.exception.status_code, 403, status)
        with self.assertRaises(DomainError):
            services.require_approved_creator(None)

    def test_create_product_and_service_with_details(self):
        product = make_product(
            self.creator, self.cats["crochet"], publish=False,
            details={"quantity": 5, "is_customisable": True, "preparation_days": 3},
        )
        self.assertEqual(product.status, Status.DRAFT)
        self.assertEqual(product.product.quantity, 5)
        self.assertRegex(product.slug, r"^crochet-teddy-[0-9a-f]{8}$")
        self.assertFalse(hasattr(product, "service"))

        service = make_service(
            self.creator, self.cats["mehndi"], publish=False, offers_online=True,
            details={"pricing_unit": "PER_HOUR", "experience_years": 6},
        )
        self.assertEqual(service.service.pricing_unit, "PER_HOUR")
        self.assertEqual(service.fulfilment_options, ["creator_travel", "online"])

    def test_category_and_fulfilment_validation(self):
        cases = [
            (make_product, {"category": self.cats["mehndi"]}, "category"),      # wrong kind
            (make_product, {"category": self.cats["handmade"]}, "category"),    # has subcategories
            (make_service, {"category": self.cats["crochet"]}, "category"),
            (make_product, {"category": self.cats["crochet"], "offers_pickup": False}, "fulfilment"),
            (make_product, {"category": self.cats["crochet"], "offers_online": True}, "fulfilment"),
            (make_service, {"category": self.cats["mehndi"], "offers_courier": True}, "fulfilment"),
        ]
        for factory, kwargs, field in cases:
            category = kwargs.pop("category")
            with self.assertRaises(DomainError, msg=kwargs) as ctx:
                factory(self.creator, category, publish=False, **kwargs)
            self.assertIn(field, ctx.exception.errors)

        self.cats["crochet"].is_active = False
        self.cats["crochet"].save()
        with self.assertRaises(DomainError):
            make_product(self.creator, self.cats["crochet"], publish=False)

    def test_product_needs_an_image_to_publish_but_service_does_not(self):
        product = make_product(self.creator, self.cats["crochet"], publish=False)
        with self.assertRaises(DomainError) as ctx:
            services.publish(product)
        self.assertEqual(ctx.exception.code, "image_required")
        services.add_image(product, image_file())
        services.publish(product)
        self.assertEqual(product.status, Status.PUBLISHED)
        self.assertIsNotNone(product.published_at)

        service = make_service(self.creator, self.cats["mehndi"], publish=False)
        services.publish(service)
        self.assertEqual(service.status, Status.PUBLISHED)

    def test_lifecycle_and_forbidden_transitions(self):
        listing = make_product(self.creator, self.cats["crochet"])
        first_published = listing.published_at
        with self.assertRaises(InvalidStatusTransition):
            services.publish(listing)
        services.pause(listing)
        with self.assertRaises(InvalidStatusTransition):
            services.pause(listing)
        services.publish(listing)
        self.assertEqual(listing.published_at, first_published)  # re-publishing isn't "newly added"
        services.archive(listing)
        self.assertEqual(listing.status, Status.ARCHIVED)
        for action in (services.publish, services.pause, services.archive):
            with self.assertRaises(InvalidStatusTransition):
                action(listing)
        with self.assertRaises(InvalidStatusTransition):
            services.update_listing(listing, title="New")

    def test_update_keeps_slug_and_type_details(self):
        listing = make_product(self.creator, self.cats["crochet"])
        slug = listing.slug
        services.update_listing(listing, title="Renamed", price=Decimal("500"), details={"quantity": 0})
        listing.refresh_from_db()
        self.assertEqual((listing.title, listing.slug, listing.price), ("Renamed", slug, Decimal("500")))
        self.assertEqual(listing.product.quantity, 0)
        self.assertEqual(listing.status, Status.PUBLISHED)

    def test_suspended_creator_cannot_change_listings(self):
        listing = make_product(self.creator, self.cats["crochet"])
        self.creator.approval_status = Approval.SUSPENDED
        self.creator.save()
        for action in (
            lambda: services.update_listing(listing, title="x"),
            lambda: services.pause(listing),
            lambda: services.archive(listing),
            lambda: services.add_image(listing, image_file()),
            lambda: services.delete_image(listing.images.first()),
        ):
            with self.assertRaises(DomainError) as ctx:
                action()
            self.assertEqual(ctx.exception.code, "creator_suspended")

    def test_moderation(self):
        admin = User.objects.create_superuser("root", "root@example.com", "Ebse-test-pass-42")
        listing = make_product(self.creator, self.cats["crochet"])
        with self.assertRaises(DomainError):
            services.remove(listing, admin, "  ")
        services.remove(listing, admin, "Prohibited item.")
        self.assertEqual((listing.status, listing.moderation_note, listing.moderated_by), (Status.REMOVED, "Prohibited item.", admin))
        for action in (services.publish, services.pause, services.archive):
            with self.assertRaises(DomainError):
                action(listing)
        with self.assertRaises(DomainError) as ctx:
            services.update_listing(listing, title="x")
        self.assertEqual(ctx.exception.code, "listing_removed")
        services.restore(listing, admin)
        self.assertEqual((listing.status, listing.moderation_note), (Status.PAUSED, ""))


# Images ---------------------------------------------------------------------------------------

class ListingImageTests(TestCase):
    def setUp(self):
        self.cats = make_categories()
        self.listing = make_product(make_creator(), self.cats["crochet"], publish=False)

    def test_upload_is_reencoded_resized_and_stripped_of_metadata(self):
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"          # Make
        exif[0x8825] = {1: "N", 2: (10.0, 1.0, 2.0), 3: "E", 4: (76.0, 20.0, 30.0)}  # GPS
        upload = image_file("phone.jpg", size=(3000, 2000), fmt="JPEG", exif=exif)
        self.assertTrue(Image.open(upload).getexif())
        upload.seek(0)

        image = services.add_image(self.listing, upload)

        stored = Image.open(image.image)
        self.assertEqual(stored.format, "JPEG")
        self.assertLessEqual(max(stored.size), 1600)
        self.assertEqual(dict(stored.getexif()), {})
        self.assertLessEqual(max(Image.open(image.thumbnail).size), 480)
        self.assertTrue(image.image.name.startswith(f"listings/{self.listing.pk}/"))
        self.assertNotIn("phone", image.image.name)

    def test_rejects_non_images_wrong_formats_and_big_files(self):
        bad_uploads = [
            SimpleUploadedFile("evil.jpg", b"<script>alert(1)</script>", content_type="image/jpeg"),
            image_file("anim.gif", fmt="GIF"),
            SimpleUploadedFile("big.png", b"0" * (5 * 1024 * 1024 + 1), content_type="image/png"),
        ]
        for upload in bad_uploads:
            with self.assertRaises(DomainError) as ctx:
                services.add_image(self.listing, upload)
            self.assertEqual(ctx.exception.code, "invalid_image", upload.name)
        self.assertEqual(self.listing.images.count(), 0)

    def test_transparent_png_is_flattened(self):
        buffer = io.BytesIO()
        Image.new("RGBA", (50, 50), (255, 0, 0, 0)).save(buffer, format="PNG")
        image = services.add_image(self.listing, SimpleUploadedFile("t.png", buffer.getvalue()))
        self.assertEqual(Image.open(image.image).mode, "RGB")

    def test_limit_order_and_delete(self):
        images = [services.add_image(self.listing, image_file()) for _ in range(6)]
        with self.assertRaises(DomainError) as ctx:
            services.add_image(self.listing, image_file())
        self.assertEqual(ctx.exception.code, "too_many_images")

        new_order = [images[2].pk, *[i.pk for i in images if i != images[2]]]
        services.reorder_images(self.listing, new_order)
        self.assertEqual(self.listing.images.first(), images[2])
        with self.assertRaises(DomainError):
            services.reorder_images(self.listing, new_order[:3])

        name = images[0].image.name
        storage = images[0].image.storage
        with self.captureOnCommitCallbacks(execute=True):
            services.delete_image(images[0])
        self.assertFalse(storage.exists(name))
        self.assertEqual(self.listing.images.count(), 5)

    def test_published_product_keeps_its_last_image(self):
        image = services.add_image(self.listing, image_file())
        services.publish(self.listing)
        with self.assertRaises(DomainError) as ctx:
            services.delete_image(image)
        self.assertEqual(ctx.exception.code, "image_required")


# Creator management API -----------------------------------------------------------------------

PRODUCT_PAYLOAD = {
    "listing_type": "PRODUCT",
    "category": "crochet",
    "title": "Crochet Teddy",
    "description": "Soft handmade teddy.",
    "price": "450.00",
    "offers_pickup": True,
    "product": {"quantity": 3, "is_customisable": True, "customisation_details": "Any colour."},
}


class MyListingsApiTests(APITestBase):
    url = reverse("my-listings")

    def setUp(self):
        super().setUp()
        self.cats = make_categories()
        self.creator = make_creator()
        self.authenticate(self.creator.user)

    def detail(self, listing, name="my-listing", **kwargs):
        return reverse(name, kwargs={"pk": listing.pk, **kwargs})

    def test_permission_matrix_for_creating(self):
        self.logout_client()
        self.assertEqual(self.client.post(self.url, PRODUCT_PAYLOAD, format="json").status_code, 401)

        self.authenticate(make_user("customer", "customer@example.com"))
        response = self.client.post(self.url, PRODUCT_PAYLOAD, format="json")
        self.assertEqual((response.status_code, response.data["code"]), (403, "approved_creator_required"))
        self.assertEqual(self.client.get(self.url).status_code, 403)

        for i, status in enumerate([Approval.DRAFT, Approval.PENDING_REVIEW, Approval.REJECTED, Approval.SUSPENDED]):
            self.authenticate(make_creator(f"user{i}", status=status).user)
            self.assertEqual(self.client.post(self.url, PRODUCT_PAYLOAD, format="json").status_code, 403, status)
            self.assertEqual(self.client.get(self.url).status_code, 200, status)
        self.assertEqual(Listing.objects.count(), 0)

    def test_create_product(self):
        response = self.client.post(self.url, PRODUCT_PAYLOAD, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        data = response.json()
        self.assertEqual(data["status"], "DRAFT")
        self.assertEqual(data["category"], {"name": "Crochet", "slug": "crochet", "parent": {"name": "Handmade", "slug": "handmade", "kind": "PRODUCT"}})
        self.assertEqual(data["product"]["quantity"], 3)
        self.assertIsNone(data["service"])
        self.assertEqual(Listing.objects.get().creator, self.creator)

    def test_create_service(self):
        payload = {
            "listing_type": "SERVICE", "category": "mehndi", "title": "Bridal Mehndi",
            "description": "Designs.", "price": "2000", "offers_creator_travel": True, "offers_online": True,
            "service": {"pricing_unit": "PER_HOUR", "experience_years": 6, "expected_duration": "3 hours"},
        }
        data = self.client.post(self.url, payload, format="json").json()
        self.assertEqual(data["service"]["pricing_unit"], "PER_HOUR")
        self.assertIsNone(data["product"])

    def test_validation_errors(self):
        response = self.client.post(self.url, {"listing_type": "PRODUCT", "price": "0"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data["errors"]), {"category", "title", "description", "price"})

        wrong_block = {**PRODUCT_PAYLOAD, "service": {"pricing_unit": "FIXED"}}
        self.assertIn("service", self.client.post(self.url, wrong_block, format="json").data["errors"])

        nested = {**PRODUCT_PAYLOAD, "product": {"quantity": -1}}
        self.assertIn("quantity", self.client.post(self.url, nested, format="json").data["errors"]["product"])

        no_fulfilment = {**PRODUCT_PAYLOAD, "offers_pickup": False}
        response = self.client.post(self.url, no_fulfilment, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("fulfilment", response.data["errors"])

    def test_update_cannot_change_type_status_or_owner(self):
        listing = make_product(self.creator, self.cats["crochet"], publish=False)
        response = self.client.patch(
            self.detail(listing),
            {"title": "Renamed", "listing_type": "SERVICE", "status": "PUBLISHED", "is_featured": True, "product": {"quantity": 9}},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        listing.refresh_from_db()
        self.assertEqual((listing.title, listing.listing_type, listing.status, listing.is_featured), ("Renamed", "PRODUCT", "DRAFT", False))
        self.assertEqual(listing.product.quantity, 9)

    def test_full_flow_with_images(self):
        listing_id = self.client.post(self.url, PRODUCT_PAYLOAD, format="json").data["id"]
        base = reverse("my-listing", kwargs={"pk": listing_id})

        blocked = self.client.post(f"{base}publish/")
        self.assertEqual((blocked.status_code, blocked.data["code"]), (400, "image_required"))

        upload = self.client.post(f"{base}images/", {"image": image_file()}, format="multipart")
        self.assertEqual(upload.status_code, 201, upload.data)
        self.assertTrue(upload.data["image"].startswith("http://testserver/"))
        second = self.client.post(f"{base}images/", {"image": image_file()}, format="multipart").data

        bad = self.client.post(f"{base}images/", {"image": SimpleUploadedFile("x.jpg", b"nope")}, format="multipart")
        self.assertEqual((bad.status_code, bad.data["code"]), (400, "invalid_image"))

        reordered = self.client.post(f"{base}images/reorder/", {"order": [second["id"], upload.data["id"]]}, format="json")
        self.assertEqual(reordered.data["images"][0]["id"], second["id"])

        published = self.client.post(f"{base}publish/")
        self.assertEqual(published.data["status"], "PUBLISHED")
        self.assertEqual(self.client.post(f"{base}publish/").status_code, 409)
        self.assertEqual(self.client.post(f"{base}pause/").data["status"], "PAUSED")

        self.assertEqual(self.client.delete(f"{base}images/{second['id']}/").status_code, 204)
        self.assertEqual(self.client.delete(base).status_code, 204)
        self.assertEqual(self.client.get(base).status_code, 404)
        self.assertEqual(self.client.get(self.url).data, [])
        self.assertEqual(Listing.objects.get(pk=listing_id).status, "ARCHIVED")

    def test_creators_cannot_touch_each_others_listings(self):
        other = make_product(make_creator("ravi"), self.cats["crochet"])
        image = other.images.first()
        calls = [
            self.client.get(self.detail(other)),
            self.client.patch(self.detail(other), {"title": "Hacked"}, format="json"),
            self.client.delete(self.detail(other)),
            self.client.post(self.detail(other, "my-listing-pause")),
            self.client.post(self.detail(other, "my-listing-images"), {"image": image_file()}, format="multipart"),
            self.client.delete(self.detail(other, "my-listing-image", image_id=image.pk)),
        ]
        self.assertEqual([r.status_code for r in calls], [404] * len(calls))
        other.refresh_from_db()
        self.assertEqual((other.title, other.status, other.images.count()), ("Crochet Teddy", "PUBLISHED", 1))
        self.assertEqual(self.client.get(self.url).data, [])

    def test_suspended_creator_is_read_only(self):
        listing = make_product(self.creator, self.cats["crochet"])
        creator_services.suspend(self.creator, make_user("staff", "staff@example.com", is_staff=True), "Under review.")
        self.assertEqual(len(self.client.get(self.url).data), 1)
        writes = [
            self.client.post(self.url, PRODUCT_PAYLOAD, format="json"),
            self.client.patch(self.detail(listing), {"title": "x"}, format="json"),
            self.client.post(self.detail(listing, "my-listing-pause")),
            self.client.delete(self.detail(listing)),
            self.client.post(self.detail(listing, "my-listing-images"), {"image": image_file()}, format="multipart"),
        ]
        self.assertEqual([r.status_code for r in writes], [403] * len(writes))

    def test_removed_listing_is_visible_to_creator_with_reason_but_locked(self):
        listing = make_product(self.creator, self.cats["crochet"])
        services.remove(listing, make_user("staff", "staff@example.com", is_staff=True), "Prohibited item.")
        data = self.client.get(self.detail(listing)).data
        self.assertEqual((data["status"], data["moderation_note"]), ("REMOVED", "Prohibited item."))
        response = self.client.post(self.detail(listing, "my-listing-publish"))
        self.assertEqual(response.status_code, 409)
        response = self.client.patch(self.detail(listing), {"title": "x"}, format="json")
        self.assertEqual((response.status_code, response.data["code"]), (403, "listing_removed"))


# Public marketplace API -----------------------------------------------------------------------

class PublicListingsApiTests(APITestBase):
    url = reverse("listings")

    def setUp(self):
        super().setUp()
        self.cats = make_categories()
        self.kochi = make_creator("asha", city="Kochi", lat="10.016", lng="76.342")
        self.tvm = make_creator("ravi", city="thiruvananthapuram", lat="8.524", lng="76.937")  # ~170 km away
        self.teddy = make_product(self.kochi, self.cats["crochet"], title="Crochet Teddy", price="450",
                                  details={"is_customisable": True})
        self.blanket = make_product(self.tvm, self.cats["crochet"], title="Baby Blanket", price="1200")
        self.mehndi = make_service(self.kochi, self.cats["mehndi"], title="Bridal Mehndi", price="2000",
                                   details={"pricing_unit": "PER_HOUR"})
        self.client.credentials(HTTP_AUTHORIZATION="Bearer garbage")  # browsing never needs a valid token

    def titles(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200, response.data)
        return [item["title"] for item in response.data["results"]]

    def test_card_shape_and_absolute_image_urls(self):
        response = self.client.get(self.url)
        self.assertEqual(response.data["count"], 3)
        card = next(i for i in response.json()["results"] if i["title"] == "Crochet Teddy")
        self.assertEqual(card["price"], "450.00")
        self.assertTrue(card["is_customisable"])
        self.assertIsNone(card["pricing_unit"])
        self.assertTrue(card["cover"].startswith("http://testserver/"))
        self.assertEqual(card["creator"], {
            "slug": "asha-studio", "display_name": "Asha Studio", "photo": None, "is_verified": True,
            "area": "Kakkanad", "city": "Kochi", "is_accepting_orders": True,
        })
        self.assertIsNone(card["distance_km"])

    def test_only_published_listings_of_approved_active_creators(self):
        make_product(self.kochi, self.cats["crochet"], title="Draft", publish=False)
        paused = make_product(self.kochi, self.cats["crochet"], title="Paused")
        services.pause(paused)
        archived = make_product(self.kochi, self.cats["crochet"], title="Archived")
        services.archive(archived)
        removed = make_product(self.kochi, self.cats["crochet"], title="Removed")
        services.remove(removed, self.kochi.user, "x")
        self.assertCountEqual(self.titles(), ["Crochet Teddy", "Baby Blanket", "Bridal Mehndi"])
        for listing in (paused, archived, removed):
            self.assertEqual(self.client.get(reverse("listing-detail", args=[listing.slug])).status_code, 404)

    def test_suspension_hides_and_reinstatement_restores(self):
        staff = make_user("staff", "staff@example.com", is_staff=True)
        detail = reverse("listing-detail", args=[self.teddy.slug])
        creator_services.suspend(self.kochi, staff, "Review.")
        self.assertEqual(self.titles(), ["Baby Blanket"])
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.teddy.refresh_from_db()
        self.assertEqual(self.teddy.status, "PUBLISHED")  # untouched, only hidden

        self.kochi.refresh_from_db()
        creator_services.reinstate(self.kochi, staff)
        self.assertCountEqual(self.titles(), ["Crochet Teddy", "Baby Blanket", "Bridal Mehndi"])
        self.assertEqual(self.client.get(detail).status_code, 200)

        self.tvm.user.is_active = False
        self.tvm.user.save()
        self.assertNotIn("Baby Blanket", self.titles())

    def test_type_category_creator_and_price_filters(self):
        self.assertCountEqual(self.titles(type="product"), ["Crochet Teddy", "Baby Blanket"])
        self.assertEqual(self.titles(type="service"), ["Bridal Mehndi"])
        self.assertCountEqual(self.titles(category="handmade"), ["Crochet Teddy", "Baby Blanket"])  # parent includes children
        self.assertCountEqual(self.titles(category="crochet"), ["Crochet Teddy", "Baby Blanket"])
        self.assertEqual(self.titles(category="mehndi"), ["Bridal Mehndi"])
        self.assertEqual(self.titles(creator="ravi-studio"), ["Baby Blanket"])
        self.assertEqual(self.titles(min_price="1000", max_price="1500"), ["Baby Blanket"])
        self.assertEqual(self.titles(customisable="true"), ["Crochet Teddy"])
        self.assertEqual(self.titles(fulfilment="creator_travel"), ["Bridal Mehndi"])

    def test_search(self):
        self.assertEqual(self.titles(q="teddy"), ["Crochet Teddy"])
        self.assertEqual(self.titles(q="BRIDAL mehndi"), ["Bridal Mehndi"])
        self.assertCountEqual(self.titles(q="handmade"), ["Crochet Teddy", "Baby Blanket"])  # category name
        self.assertEqual(self.titles(q="ravi"), ["Baby Blanket"])                             # creator name
        self.assertEqual(self.titles(q="teddy blanket"), [])                                   # all words must match
        self.assertEqual(self.titles(q="100% _"), [])                                          # LIKE wildcards are literal

    def test_sorting_and_featured(self):
        self.assertEqual(self.titles(ordering="price"), ["Crochet Teddy", "Baby Blanket", "Bridal Mehndi"])
        self.assertEqual(self.titles(ordering="-price"), ["Bridal Mehndi", "Baby Blanket", "Crochet Teddy"])
        self.assertEqual(self.titles()[0], "Bridal Mehndi")  # newest first by default
        Listing.objects.filter(pk=self.teddy.pk).update(is_featured=True)
        self.assertEqual(self.titles(ordering="featured")[0], "Crochet Teddy")

    def test_location_filters_and_distance(self):
        near_kochi = {"lat": "9.98", "lng": "76.30"}
        response = self.client.get(self.url, {**near_kochi, "ordering": "distance"})
        results = response.json()["results"]
        self.assertEqual(results[-1]["title"], "Baby Blanket")
        self.assertTrue(1 <= results[0]["distance_km"] <= 10)
        self.assertTrue(150 <= results[-1]["distance_km"] <= 190)
        self.assertIsInstance(results[0]["distance_km"], int)

        self.assertCountEqual(self.titles(**near_kochi, radius_km=25), ["Crochet Teddy", "Bridal Mehndi"])
        self.assertEqual(len(self.titles(**near_kochi, radius_km=300)), 3)
        self.assertCountEqual(self.titles(city="KOCHI"), ["Crochet Teddy", "Bridal Mehndi"])

        # Courier and online listings are available everywhere.
        courier = make_product(self.tvm, self.cats["crochet"], title="Shipped Scarf", offers_courier=True)
        self.assertIn(courier.title, self.titles(**near_kochi, radius_km=25))
        self.assertIn(courier.title, self.titles(city="Kochi"))

    def test_creator_without_coordinates_has_unknown_distance(self):
        nowhere = make_creator("nomad", city="Kochi")
        type(nowhere).objects.filter(pk=nowhere.pk).update(latitude=None, longitude=None)
        make_product(nowhere, self.cats["crochet"], title="Nomad scarf")
        results = self.client.get(self.url, {"lat": "9.98", "lng": "76.30", "ordering": "distance"}).json()["results"]
        scarf = next(r for r in results if r["title"] == "Nomad scarf")
        self.assertIsNone(scarf["distance_km"])
        self.assertEqual(results[-1]["title"], "Nomad scarf")  # unknown distances sort last
        self.assertNotIn("Nomad scarf", self.titles(lat="9.98", lng="76.30", radius_km=500))

    def test_filter_validation(self):
        for params in ({"lat": "10"}, {"radius_km": "10"}, {"type": "gadget"}, {"ordering": "random"}, {"lat": "100", "lng": "0"}):
            response = self.client.get(self.url, params)
            self.assertEqual(response.status_code, 400, params)
            self.assertEqual(response.data["code"], "validation_error")

    def test_pagination(self):
        for i in range(30):
            make_service(self.kochi, self.cats["mehndi"], title=f"Service {i}")
        first = self.client.get(self.url)
        self.assertEqual((first.data["count"], len(first.data["results"])), (33, 24))
        self.assertIsNotNone(first.data["next"])
        self.assertEqual(len(self.client.get(self.url, {"page": 2}).data["results"]), 9)
        self.assertEqual(len(self.client.get(self.url, {"page_size": 500}).data["results"]), 33 if 33 < 48 else 48)
        self.assertEqual(self.client.get(self.url, {"page": 99}).status_code, 404)

    def test_list_query_count_is_constant(self):
        for i in range(10):
            make_product(self.kochi, self.cats["crochet"], title=f"Item {i}")
        with self.assertNumQueries(3):  # count + page + images
            self.client.get(self.url)

    def test_detail_for_product_and_service(self):
        product = self.client.get(reverse("listing-detail", args=[self.teddy.slug]), {"lat": "9.98", "lng": "76.30"}).json()
        self.assertEqual(product["product"]["is_customisable"], True)
        self.assertIsNone(product["service"])
        self.assertEqual(len(product["images"]), 1)
        self.assertEqual(product["category"]["parent"]["slug"], "handmade")
        self.assertEqual(product["service_radius_km"], 15)
        self.assertIsInstance(product["distance_km"], int)

        service = self.client.get(reverse("listing-detail", args=[self.mehndi.slug])).json()
        self.assertEqual(service["service"]["pricing_unit"], "PER_HOUR")
        self.assertEqual(service["pricing_unit"], "PER_HOUR")
        self.assertIsNone(service["product"])
        self.assertEqual(service["fulfilment"], ["creator_travel"])

    def test_public_responses_never_contain_private_data(self):
        bodies = [
            self.client.get(self.url, {"lat": "9.98", "lng": "76.30"}).content.decode(),
            self.client.get(reverse("listing-detail", args=[self.teddy.slug])).content.decode(),
            self.client.get(reverse("creators-list")).content.decode(),
        ]
        private = ["latitude", "longitude", "10.016", "76.342", "8.524", "asha@example.com", "9876543210",
                   str(self.kochi.user.pk), str(self.kochi.pk), "moderation_note", "pincode", "682030"]
        for body in bodies:
            for value in private:
                self.assertNotIn(value, body)

    def test_cities(self):
        make_product(make_creator("meera", city="  kochi "), self.cats["crochet"], title="Dup city")
        make_product(make_creator("hidden", city="Delhi", status=Approval.SUSPENDED and Approval.APPROVED), self.cats["crochet"], publish=False)
        self.assertEqual(self.client.get(reverse("listing-cities")).data, ["Kochi", "Thiruvananthapuram"])

    def test_creator_list(self):
        make_creator("pending", status=Approval.PENDING_REVIEW)
        data = self.client.get(reverse("creators-list")).data
        self.assertEqual(data["count"], 2)
        by_slug = {c["slug"]: c for c in data["results"]}
        self.assertEqual(by_slug["asha-studio"]["listing_count"], 2)
        self.assertTrue(by_slug["asha-studio"]["is_verified"])

    def creator_slugs(self, **params):
        response = self.client.get(reverse("creators-list"), params)
        self.assertEqual(response.status_code, 200, response.data)
        return {c["slug"]: c["listing_count"] for c in response.data["results"]}

    def test_creator_search(self):
        new = make_creator("noor", city="Kannur", lat="11.87", lng="75.37", offers_courier=False)
        new.bio = "Posters and logos"
        new.save()
        self.assertEqual(self.creator_slugs(q="posters"), {new.slug: 0})  # listings aren't required
        self.assertEqual(self.creator_slugs(q="crochet teddy"), {"asha-studio": 2})  # by what they offer
        self.assertEqual(self.creator_slugs(q="nothing-like-this"), {})
        make_creator("posters", status=Approval.PENDING_REVIEW)
        self.assertEqual(self.creator_slugs(q="posters"), {new.slug: 0})

    def test_creator_location(self):
        new = make_creator("noor", city="Kannur", lat="11.87", lng="75.37", offers_courier=False)
        self.assertIn(new.slug, self.creator_slugs(city="kannur"))
        self.assertNotIn(new.slug, self.creator_slugs(city="Delhi"))
        self.assertIn(new.slug, self.creator_slugs(lat="11.9", lng="75.4", radius_km="25"))
        self.assertNotIn(new.slug, self.creator_slugs(lat="28.6", lng="77.2", radius_km="25"))
        new.offers_courier = True
        new.save()
        self.assertIn(new.slug, self.creator_slugs(city="Delhi"))  # courier reaches everywhere
        for bad in ({"lat": "9.9"}, {"radius_km": "5"}):
            self.assertEqual(self.client.get(reverse("creators-list"), bad).status_code, 400)


# Admin ----------------------------------------------------------------------------------------

class CatalogAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("root", "root@example.com", "Ebse-test-pass-42")
        self.client.force_login(self.admin)
        self.cats = make_categories()
        self.listing = make_product(make_creator(), self.cats["crochet"])
        self.changelist = reverse("admin:catalog_listing_changelist")

    def run_action(self, action, **extra):
        data = {"action": action, "_selected_action": [self.listing.pk], **extra}
        return self.client.post(self.changelist, data, follow=True)

    def test_staff_can_find_and_edit_creator_added_categories(self):
        category, _ = services.add_category(self.listing.creator, name="Resin Art", listing_type="PRODUCT")
        url = reverse("admin:catalog_category_changelist")
        response = self.client.get(url, {"created_by__isempty": "0"})
        self.assertEqual([c.name for c in response.context["cl"].result_list], ["Resin Art"])
        self.assertContains(self.client.get(reverse("admin:catalog_category_change", args=[category.pk])), "Asha Studio")

    def test_remove_requires_reason_then_restore(self):
        page = self.run_action("remove_listings")
        self.assertContains(page, "Remove listings")
        self.assertContains(self.run_action("remove_listings", apply="1", note=""), "This field is required")
        self.run_action("remove_listings", apply="1", note="Prohibited item.")
        self.listing.refresh_from_db()
        self.assertEqual((self.listing.status, self.listing.moderated_by), ("REMOVED", self.admin))

        self.run_action("restore_listings")
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, "PAUSED")

    def test_pages_render_and_listings_cannot_be_added(self):
        self.assertEqual(self.client.get(self.changelist).status_code, 200)
        change = self.client.get(reverse("admin:catalog_listing_change", args=[self.listing.pk]))
        self.assertContains(change, "Crochet Teddy")
        self.assertNotIn("status", change.context["adminform"].form.fields)
        self.assertEqual(self.client.get(reverse("admin:catalog_listing_add")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:catalog_category_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:catalog_category_add")).status_code, 200)

    def test_featured_flag_from_changelist(self):
        self.assertFalse(ListingImage.objects.none().exists())
        Listing.objects.filter(pk=self.listing.pk).update(is_featured=True)
        self.assertContains(self.client.get(self.changelist, {"is_featured__exact": "1"}), "Crochet Teddy")
