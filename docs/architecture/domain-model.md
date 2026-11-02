# EBSE — Domain Model & API Architecture (MVP)

Status: phases 1–5 (accounts, creator profile, categories, listings, search/location) are
**implemented**; see `docs/plans/accounts-and-roles.md` and the code. Later phases are still a
draft. As built, `catalog` differs from the sketch below in two ways: type-specific fields live in
`ProductDetails` / `ServiceDetails` (one-to-one with `Listing`), and creators have no direct
category link (their categories are those of their listings).

Source: EBSE Startup Master Document (§ numbers below refer to it) + approved decisions in
`CLAUDE.md`. Items marked **⚠ Decision needed** are not defined by the master document and must
be confirmed before that phase is built.

---

## 1. Django apps (modular monolith)

| App | Owns | Phase |
|---|---|---|
| `core` | Health check, shared abstract models (UUID + timestamps), geo helpers (distance), shared permissions, pagination | exists / extended in 1 |
| `users` | `User`, authentication (JWT), email verification, password reset | 1 |
| `creators` | `CreatorProfile`, approval status, service area, fulfilment options | 1–2 |
| `catalog` | `Category` tree, `Listing` (products + services), `ListingImage`, portfolio | 3–4 |
| `requirements` | "I Need…" `Requirement` | 6 |
| `quotations` | `Quotation`, `QuotationLine` | 6 |
| `messaging` | `Conversation`, `Message`, contact-info flagging | 6 (alongside quotations) |
| `orders` | `Cart`, `CartItem`, `Order`, `OrderItem`, `OrderStatusEvent` | 7 |
| `payments` | `Payment`, provider interface + mock provider, `PlatformFeeConfig` | 8 |
| `reviews` | `Review` | 9 |
| `support` | `Complaint` | with orders (needs order context) |
| `rewards` | not built — see §6 | 10 (deferred) |

Search/location (phase 5) is not its own app: it is query logic over `catalog` + `creators`
using `core` geo helpers.

## 2. Entity overview

```mermaid
erDiagram
    User ||--o| CreatorProfile : "becomes (optional)"
    CreatorProfile }o--o{ Category : "works in"
    Category ||--o{ Category : "parent/child"
    CreatorProfile ||--o{ Listing : owns
    Category ||--o{ Listing : classifies
    Listing ||--o{ ListingImage : has
    User ||--o{ Requirement : "posts (as customer)"
    Requirement }o--|| Category : in
    Requirement ||--o{ Quotation : receives
    CreatorProfile ||--o{ Quotation : sends
    Quotation ||--|{ QuotationLine : "itemised as"
    User ||--o{ Conversation : "customer side"
    CreatorProfile ||--o{ Conversation : "creator side"
    Conversation ||--o{ Message : contains
    User ||--o| Cart : has
    Cart ||--o{ CartItem : contains
    CartItem }o--|| Listing : references
    User ||--o{ Order : "places (as customer)"
    CreatorProfile ||--o{ Order : fulfils
    Order ||--|{ OrderItem : contains
    Order |o--o| Quotation : "created from (optional)"
    Order ||--o{ Payment : "paid by"
    Order ||--o| Review : "reviewed by"
    Order ||--o{ Complaint : "may have"
```

### Key entities (abbreviated fields)

All domain models: UUID PK, `created_at`, `updated_at`.

**User** (`users`) — exists. Every user is a Customer; no separate Customer table (see
accounts plan). Fields: username and email (both unique, case-insensitive; login with either),
first/last name, phone, `is_email_verified`, `is_phone_verified`.

**CreatorProfile** (`creators`) — `user` (1:1), `display_name` (name/brand), `slug`, `bio`,
`profile_image`, `categories` (M2M), area/locality, city, pincode, approx lat/lng,
`service_radius_km`, fulfilment flags (pickup / creator delivery / creator travel / courier),
`approval_status` (+ audit fields). Rating, completed orders, response rate are **derived**
(computed or cached from orders/reviews/messages), not hand-entered. (§15)

**Category** (`catalog`) — `name`, `slug`, `parent` (nullable self-FK), `kind`
(product / service / both), `is_active`, `sort_order`. Admin-managed. Two levels is enough for
MVP; the UI may show only top-level at first.

**Listing** (`catalog`) — one table for products and services (shared search, cart, ordering):
- common: `creator`, `category`, `listing_type` (`PRODUCT` / `SERVICE`), title, description,
  price, `status` (draft / published / paused), location (defaults from creator), fulfilment
  options, availability.
- product (§16): quantity, delivery charge, `is_customisable` + customisation options,
  fulfilment time.
- service (§17): `pricing_unit` (fixed / per hour / per day …), starting price, service radius
  override, travel charge, expected duration.
- Rule: only creators with `approval_status = APPROVED` can set `status = published`.
- "Custom product" (§8) = a `PRODUCT` listing with `is_customisable = true` — no separate type
  (approved decision).

**ListingImage** — listing, image, order. Portfolio items (§15) use the same pattern on
`CreatorProfile` (`PortfolioItem`).

**Requirement** (`requirements`) — customer, category, title, description, location (area,
pincode, lat/lng), required date, duration, budget, `expires_at`, `status`
(open / accepted / expired / cancelled). (§10)

**Quotation** (`quotations`) — creator, customer, source (`requirement` FK or `listing` FK for
"Customise this"), `status` (sent / accepted / rejected / expired / withdrawn), `valid_until`,
notes, total (computed from lines). **QuotationLine** — `kind` (base / customisation / travel /
delivery / other), description, amount. (§19, Appendix A)

**Conversation / Message** (`messaging`) — one conversation per (customer, creator) pair with
optional context links (listing / requirement / quotation / order). Message: sender, body,
optional image, `contains_contact_info` flag, `read_at`. Polling only. (§20)

**Cart / CartItem** (`orders`) — one cart per user; item → listing, quantity, unit-price
snapshot.

**Order / OrderItem** (`orders`) — `number` (human readable, e.g. `EBSE10452`), customer,
**creator (one creator per order)**, optional `quotation`, status, subtotal, delivery/travel
charges, `platform_fee` (snapshot), total, fulfilment method, delivery address snapshot.
OrderItem snapshots title/price so later listing edits don't change history.
**OrderStatusEvent** — audit log of every status change (who, when, from → to). (§21)

**Payment** (`payments`) — order, provider (`mock`, later razorpay/cashfree…), provider
reference, amount, currency (`INR`), status (created / succeeded / failed / refunded), raw
provider payload (JSON). Provider-specific code lives behind a small interface; a `MockProvider`
is used until the provider is chosen. (§22)

**PlatformFeeConfig** (`payments`) — admin-editable fee rule (fixed amount now; the shape allows
percentage/hybrid later, §24). The fee in effect is **copied onto each order** at creation.

**Review** (`reviews`) — order (1:1), customer, creator, rating 1–5, text. Allowed only when the
order is completed and only by that order's customer. (§26)

**Complaint** (`support`) — submitted by any user, optional order/listing/user reference,
category, description, status (open / in review / resolved / closed), admin notes. Managed in
Django Admin.

## 3. Cross-cutting design

- **Money:** `DecimalField(max_digits=12, decimal_places=2)`, currency fixed to INR.
- **Location:** shared abstract fields (area, city, pincode, `latitude`, `longitude` as
  decimals rounded to ~3 dp ≈ 100 m). Distance uses haversine in the backend; a cheap
  lat/lng bounding-box filter first, then exact distance. No PostGIS for MVP (can be added later
  without changing the API).
- **Privacy:** public APIs return area/locality + approximate distance only, never exact
  coordinates of a home-based creator.
- **Media:** all files go through Django `STORAGES`. Local filesystem in dev; S3-compatible
  bucket on staging (Supabase Storage via `django-storages`) because Render's disk is ephemeral.
  Images only, size/type validated (Pillow).
- **Status changes** for creators, orders, quotations and requirements go through service
  functions (`services.py`) that validate the transition and write audit records.
- **Admin:** every model registered in Django Admin with useful list filters/actions (approve
  creator, change order status, resolve complaint). "Basic analytics" = simple counts in admin.

## 4. API surface (`/api/v1/`)

| Area | Endpoints (indicative) |
|---|---|
| auth | `auth/register/`, `auth/token/`, `auth/token/refresh/`, `auth/logout/`, `auth/email/verify/`, `auth/email/resend/`, `auth/password/reset/`, `auth/password/reset/confirm/`, `auth/password/change/` |
| me | `users/me/` |
| creators | `creators/me/` (become/edit), `creators/me/submit/`, `creators/{slug}/` (public) |
| catalog | `categories/`, `listings/` (public search: `?category=&lat=&lng=&radius=&min_price=&max_price=&type=&customisable=&fulfilment=&rating=`), `listings/{id}/`, `creators/me/listings/` (manage own) |
| requirements | `requirements/` (customer's own), `requirements/feed/` (relevant open requirements for an approved creator), `requirements/{id}/` |
| quotations | `quotations/` (sent/received), `quotations/{id}/accept/`, `…/reject/`, `…/withdraw/` |
| messaging | `conversations/`, `conversations/{id}/messages/?after=<timestamp>` (polling) |
| orders | `cart/`, `cart/items/`, `checkout/`, `orders/`, `orders/{id}/`, `orders/{id}/<transition>/` |
| payments | `orders/{id}/pay/`, `payments/webhook/<provider>/` (later) |
| reviews | `orders/{id}/review/`, `creators/{slug}/reviews/` |
| support | `complaints/` |

Conventions: JSON, DRF page-number pagination, DRF default error format, state changes as
explicit `POST …/<action>/` endpoints (not free PATCH of `status`).

## 5. Phase dependencies

```
1 accounts/roles ─► 2 creator profile ─► 3 categories ─► 4 listings ─► 5 search/location
                                                              │
                                                              ├─► 6 requirements + quotations + messaging
                                                              │
                                                              └─► 7 orders (cart, checkout, complaints)
                                                                     ─► 8 payments ─► 9 reviews ─► 10 rewards
```

Phase 1 and 2 are planned together (`docs/plans/accounts-and-roles.md`). The creator↔category
link is added in phase 3 because categories don't exist yet.

## 6. Rewards (deferred)

Not built. Kept possible by: orders storing an explicit breakdown (subtotal, charges, fee,
discount, total), so a future `RewardLedger` (points earned/spent per user, referencing orders)
can be added without changing existing tables.

## 7. Open decisions for later phases

> Resolved 2026-11-02 and implemented: 2 (customise = private request), 4 (who sees a request,
> budget visible), 5 (contact details hidden + flagged), 6 (availability = switch). Still open:
> 1 (multi-creator checkout and fee), 3 (order completion rules), 7 (creator earnings).


These don't block phase 1, but each must be answered before its phase starts.

1. **Multi-creator checkout & the fee (phase 7/8).** Each `Order` belongs to one creator because
   creators fulfil, complete and get reviewed independently. A cart with items from 3 creators
   becomes 3 orders. Does the customer pay **₹10 once per checkout or ₹10 per creator order**?
   And should one payment cover several orders (needs a "checkout group" + split settlement), or
   should the MVP limit checkout to one creator at a time? *Recommendation: MVP checkout = one
   creator per checkout (simple, matches "per order" fee); keep the model ready for grouped
   checkout.*
2. **"Customise this" vs "I Need…" (phase 6).** Both end in a quotation. Proposal: a
   customisation request is a `Requirement` aimed at one creator and listing
   (`target_creator`, `listing` set) instead of a separate model. Confirm.
3. **Order completion rules (phase 7).** Proposal: creator marks *fulfilled* → customer confirms
   *completed*; if the customer does nothing for N days it auto-completes; either side can raise a
   complaint instead. Need N, and whether "Reviewed" is a separate order status or just "order has
   a review".
4. **Who can see a requirement (phase 6).** Proposal: approved creators whose categories include
   the requirement's category and whose service radius covers its location. Does the budget stay
   visible to creators?
5. **Contact-info moderation (phase 6).** Options when a message contains a phone/email: (a)
   send but flag for admin, (b) mask the number/email and flag, (c) block. *Recommendation: (b)
   before an order is paid, unmasked after payment.*
6. **Availability (§15, §17).** Simple "accepting orders" switch + optional notes, or a real
   calendar/slots? *Recommendation: switch for MVP.*
7. **Creator earnings (§28).** Read-only earnings summary from completed orders is enough until a
   payment provider handles settlement?
8. **Proposed categories** — see §8; needs approval before seeding.

## 8. Categories — APPROVED 2026-10-09

> The approved, authoritative list is `backend/apps/catalog/category_seed.py` (loaded with
> `manage.py seed_categories`). It is the proposal below plus the owner-approved additions:
> Electrical, Plumbing and Furniture Work under "Repairs & Home Services" (renamed from
> "Repairs"), and App Development under "Software & Websites" (renamed from "Websites & Coding").
> Makeup and Mehndi are separate top-level categories. The text below is kept as the record of
> where each category comes from in the master document.

### Original proposal

Only categories named in the master document are included. Two levels: top-level category →
optional subcategories. `kind` says whether a category takes product listings, service listings
or both. ★ = suggested launch category (§31), shown on the home page.

| Top-level category | Kind | Subcategories | Source |
|---|---|---|---|
| ★ Gift Hampers | product | — | §7, §31 |
| ★ Handmade | product | Handmade Crafts · Jewellery · Candles & Decor · Crochet · Embroidery · Custom Gifts | §7, §31 |
| ★ Home Bakers | product | Cakes · Homemade Foods (permitted) · Pickles | §7, §31 |
| ★ Paintings & Artwork | product | Paintings · Artwork | §7, §31 |
| ★ Mehndi | service | — | §7, §31 |
| ★ Photography & Videography | service | Photography · Videography · Video Editing | §7, §31 |
| Makeup | service | — | §7 |
| Event Management | service | — | §7 |
| Tutoring | service | — | §7 |
| Design & Writing | service | Graphic Design · Writing · Digital Marketing | §7 |
| Websites & Coding | service | Websites · Coding | §7 |
| Repairs | service | — (see pending below) | §7 |

Grouping names ("Paintings & Artwork", "Design & Writing", "Websites & Coding") are labels for
items the document lists separately. They can be split into separate categories if you prefer.

**Pending your explicit approval (not in the master document as named):**
- Electrical, Plumbing — would sit under **Repairs** (doc §7 lists "repairs").
- Furniture Works — not in the document. Could be a Repairs subcategory (furniture repair) and/or
  a Handmade subcategory (custom furniture).
- "Software works" is covered by **Websites & Coding** above. Confirm whether app development is
  included.

Note: electrical, plumbing and furniture work involve visiting a customer's home and may need
trade licences. The master doc (§38) puts licensing on the creator; you may want stricter
approval for these before launch.
