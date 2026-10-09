"""The approved EBSE category list (owner approval: 2026-10-09).

Source: EBSE master document §7 and §31, plus owner-approved additions (Electrical, Plumbing,
Furniture Work, App Development). Loaded by `manage.py seed_categories`; edit there or in the
Django admin, not in migrations.

Each entry: (name, kind, featured, [subcategory names]). Order = display order.
The first six are the suggested launch categories and are featured on the home page.
"""

PRODUCT, SERVICE = "PRODUCT", "SERVICE"

CATEGORIES = [
    ("Gift Hampers", PRODUCT, True, []),
    ("Handmade", PRODUCT, True, ["Handmade Crafts", "Jewellery", "Candles & Decor", "Crochet", "Embroidery", "Custom Gifts"]),
    ("Home Bakers", PRODUCT, True, ["Cakes", "Homemade Foods", "Pickles"]),
    ("Photography & Videography", SERVICE, True, ["Photography", "Videography", "Video Editing"]),
    ("Mehndi", SERVICE, True, []),
    ("Paintings & Artwork", PRODUCT, True, ["Paintings", "Artwork"]),
    ("Makeup", SERVICE, False, []),
    ("Event Management", SERVICE, False, []),
    ("Tutoring", SERVICE, False, []),
    ("Design & Writing", SERVICE, False, ["Graphic Design", "Writing", "Digital Marketing"]),
    ("Software & Websites", SERVICE, False, ["Websites", "Coding", "App Development"]),
    ("Repairs & Home Services", SERVICE, False, ["Electrical", "Plumbing", "Furniture Work"]),
]
