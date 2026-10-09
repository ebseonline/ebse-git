import io
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.catalog import services
from apps.catalog.models import Category, ListingType
from apps.core.testing import make_user
from apps.creators.models import CreatorProfile

Approval = CreatorProfile.ApprovalStatus


def make_creator(username="asha", *, status=Approval.APPROVED, city="Kochi", lat="10.016", lng="76.342", **fields):
    user = make_user(username, f"{username}@example.com", phone="9876543210")
    return CreatorProfile.objects.create(
        user=user,
        display_name=fields.pop("display_name", f"{username.title()} Studio"),
        bio="Bio",
        area="Kakkanad",
        city=city,
        pincode="682030",
        latitude=Decimal(lat),
        longitude=Decimal(lng),
        service_radius_km=15,
        offers_pickup=True,
        approval_status=status,
        **fields,
    )


def make_categories():
    """A small tree: Handmade › Crochet (products), Mehndi (services), Tutoring (services)."""
    handmade = Category.objects.create(name="Handmade", slug="handmade", kind="PRODUCT", is_featured=True)
    crochet = Category.objects.create(name="Crochet", slug="crochet", kind="PRODUCT", parent=handmade)
    mehndi = Category.objects.create(name="Mehndi", slug="mehndi", kind="SERVICE", sort_order=1)
    return {"handmade": handmade, "crochet": crochet, "mehndi": mehndi}


def image_file(name="photo.png", size=(64, 48), fmt="PNG", color=(200, 80, 20), exif=None):
    buffer = io.BytesIO()
    image = Image.new("RGB", size, color)
    image.save(buffer, format=fmt, **({"exif": exif} if exif else {}))
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


def make_product(creator, category, *, title="Crochet Teddy", price="450", publish=True, **overrides):
    common = {"offers_pickup": True, **overrides}
    details = common.pop("details", {})
    listing = services.create_listing(
        creator,
        listing_type=ListingType.PRODUCT,
        category=category,
        title=title,
        description=f"About {title}.",
        price=Decimal(price),
        details=details,
        **common,
    )
    if publish:
        services.add_image(listing, image_file())
        services.publish(listing)
    return listing


def make_service(creator, category, *, title="Bridal Mehndi", price="2000", publish=True, **overrides):
    common = {"offers_creator_travel": True, **overrides}
    details = common.pop("details", {})
    listing = services.create_listing(
        creator,
        listing_type=ListingType.SERVICE,
        category=category,
        title=title,
        description=f"About {title}.",
        price=Decimal(price),
        details=details,
        **common,
    )
    if publish:
        services.publish(listing)
    return listing
