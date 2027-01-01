# EBSE — Everyone Buys. Everyone Sells.

Multi-sided marketplace for products and services where one account can act as both
**Customer** and **Creator**. Tagline: "Turning Skills into Opportunities."

## Source of truth

- **Product requirements:** the EBSE Startup Master Document (PDF, kept outside the repo at
  `D:\documents\EBSE_Startup_Master_Document.pdf`). It wins over anything below.
- **Current implementation state:** the code in this repo.
- **Approved product decisions:** the "Approved product decisions" section below (agreed with the
  project owner on 2026-10-01). Detailed plans live in `docs/`.

Never invent a requirement because "marketplaces usually have it". If something is ambiguous,
stop and ask the owner instead of picking a business rule.

## Terminology

Use **Customer** and **Creator** in code, API, and UI — not buyer/seller. A Creator may be a
freelancer, home business, hobbyist, or established provider. "Offering"/"Listing" = a product or
service a Creator lists.

## Business summary (from the master document)

- Products **and** services are first-class. Three listing types: ready-made product (buy now),
  custom product (customisation → quotation), service (book a creator for a requirement).
- "Customise this": a ready-made product can offer BUY and CUSTOMISE; creator quotes before the
  order is confirmed.
- Requirement marketplace: customer posts an "I Need…" request (category, location, date,
  duration, budget); relevant creators respond with quotations.
- Location: creators set operating area, service radius, fulfilment options (pickup, creator
  delivery, creator travel, courier). Show approximate area/distance; never expose a home
  creator's exact address.
- Quotations are structured (base, customisation, travel, delivery → total), not just chat text.
- Order lifecycle: Quotation → Accepted → Paid → In Progress → Completed → Reviewed.
- Revenue at launch: free to join, free to list, fixed fee (e.g. ₹10) **per successful order, not
  per item**.
- Trust: verified transactions, ratings, reviews, completed-order count, response rate,
  verification status.
- Off-platform leakage is a key risk; on-platform value (reviews, history, structured quotes,
  payments, support) is the counter.
- Core loop: Discover → Connect → Discuss → Quote → Buy/Book → Pay → Fulfil → Review → Reward → Repeat.

### MVP scope (master doc §28) — do not expand without approval

- **Customer:** registration, profile, search, categories, location/distance, listings, creator
  profiles, requirement posting, messaging, quotation, order, payment, review, basic rewards*.
- **Creator:** registration, profile, portfolio, product/service listings, pricing, radius,
  availability, enquiries, quotations, orders, earnings.
- **Admin:** users, creators, listings, categories, orders, payments, reviews, complaints, basic
  analytics.

\* Rewards are deferred until earning/spending rules are defined (see decisions).

### Explicitly NOT in the MVP (master doc §29)

AI, international payments, complex logistics, 100+ categories, advanced subscriptions,
sophisticated recommendations, large advertising system, complex analytics.

## Approved product decisions

- **Scope:** build the master-doc MVP as a custom Django/React app. Web only; mobile app later.
- **Launch city:** not finalised. **Categories:** two-level tree. The approved list (2026-10-09)
  lives in `backend/apps/catalog/category_seed.py` and is loaded with `seed_categories`; it
  includes the owner-approved additions Electrical, Plumbing, Furniture Work (under "Repairs &
  Home Services") and App Development (under "Software & Websites"). The six launch categories
  are featured; the home page shows the first four plus "Explore more". An approved creator whose
  category isn't listed can add one from the listing form; it goes live immediately (decided
  2026-12-28), records `created_by`, reuses an existing match, and staff can edit or deactivate it.
- **Accounts:** one `User` account. Every user is a Customer. "Become a Creator" creates a
  `CreatorProfile` linked to the same user. No separate buyer/seller account systems.
- **Auth:** username **or** email + password (single `identifier` login field; both unique,
  case-insensitive). Keep `phone` / `is_phone_verified` for future OTP. JWT for the SPA
  (frontend and API are on different domains) with rotating refresh tokens. Refresh token lives in
  localStorage for MVP behind one storage module, designed to move to an HttpOnly cookie once
  EBSE has its own domain.
- **Email verification** is required before: becoming a Creator, placing an order, sending
  messages, posting an "I Need…" requirement.
- **Email delivery (decided 2026-11-15):** `EMAIL_DELIVERY` = `console` (default, printed to the
  log) | `smtp` (Gmail + app password; local only, Render's free plan blocks SMTP) | `brevo` (HTTPS
  API, free 300/day; staging). Sender `EBSE <ebseonline.in@gmail.com>`, replies to the same
  mailbox; no own domain yet. Emails are plain text + branded HTML (`core/emailing.py`,
  `core/emails/base.html`). Creators are emailed on approve/reject/suspend/reinstate; staff on
  submission for review. `manage.py send_test_email <to>` checks the setup.
- **Verified Creator badge** = creator approved by admin. `is_accepting_orders` boolean =
  availability. Creator location = area, city, pincode, approximate lat/lng; no street address.
- **Tooling:** drf-spectacular for API docs; Vitest for frontend tests.
- **Creator approval:** admin-controlled approval status. Creators cannot publish offerings until
  approved. No government-ID/KYC yet.
- **Listings:** documented types are the model. Customisation is a capability/option of a
  product, not a separate product copy. Keep extensible.
- **Listings (decided 2026-10-09):** only approved creators create/publish; published listings go
  live immediately; staff can remove one with a recorded reason; a suspended creator's listings
  are hidden (not changed) and return on reinstatement. Products need ≥1 photo to publish,
  services don't. Services use a starting price + pricing unit, optional years of experience, and
  may be "Online / remote". No product condition (new/used). No free-form price negotiation or
  counter-offers: structured quotations come later.
- **Requests, quotations, messaging (decided 2026-11-02, built):**
  - "I Need…" requests need a verified email; they expire after 14 days or at the end of the
    needed-by date. Creators see open requests in categories they have published listings in,
    within their service radius / same city, or anywhere if "remote is fine"; budget is visible,
    the customer shows as first name + last initial.
  - "Customise this" (customisable products) and "Request a quote" (services) are private
    requests to that listing's creator.
  - Quotations: one per creator per request, lines base/customisation/travel/delivery/other,
    valid 1–30 days (default 7). Customer accepts or declines; accepting closes the request and
    the other quotations. No counter-offers. Accepting doesn't create an order by itself: the
    customer then uses "Order and pay".
  - Messaging: one conversation per customer–creator pair, polling (no WebSockets). Phone
    numbers (10+ digits) and emails are hidden from the other person and flagged for staff, until
    the pair has a paid order.
  - Email notifications for new message/request/quotation/acceptance; unread badge in header.
  - Creators have an optional profile photo and a portfolio (≤12 photos).
- **Orders and test payments (decided 2026-12-10, built):**
  1. One creator per checkout: the cart (products only) may hold several creators' items; each
     checkout makes one order for one creator. Services use "Book now" (hours/days for hourly or
     daily services). An accepted quotation becomes an order with the quoted lines ("Order and pay").
  2. EBSE fee: `payments.PlatformFee` (₹10 at launch, staff add a new row in Admin to change it),
     copied onto each order; 3. the customer pays it, shown as its own line.
  4. Statuses: AWAITING_PAYMENT → PAID → IN_PROGRESS → DELIVERED → COMPLETED, plus CANCELLED and
     PROBLEM_REPORTED. The creator starts and marks delivered/ready; the customer confirms. A
     delivered order completes automatically after 5 days (`complete_overdue_orders` command; also
     checked whenever orders are listed). "Reviewed" will mean "has a review".
  5. Either side can cancel before IN_PROGRESS (a paid order is refunded and stock restored); the
     creator only sees an order once it is paid. After that: "Report a problem" → staff resolve in
     Admin (mark completed, or cancel and refund).
  6. An address (+ phone) is asked for creator delivery, courier and creator travel only.
  7. Test payments only (`PAYMENT_PROVIDER=mock`): the customer chooses success/failure; no
     money moves. Stock is taken at payment. Real provider (Razorpay/Cashfree) chosen later.
  8. Contact details (and unmasked messages) are shared between the pair once an order is paid
     and not cancelled.
  9. Creators may reply once to a review (applies when reviews are built).
  Delivery charge: one per order, the highest among the items. Every amount is computed by the API.
- **Not built yet, and never shown as working:** real payments/settlement, creator earnings,
  reviews, ratings/"top sellers", rewards, complaints, in-app notification centre. Home shows "Newly
  added" (staff-featured first) and "Verified creators" instead of popularity claims.
- **Location (customers):** browser "near me" (with permission, rounded to ~1 km, kept in the
  browser) or a city picked from cities that have listings. Courier and online listings count as
  available everywhere. No maps API.
- **Cart/orders:** cart + multi-item orders; one creator per checkout (see "Orders and test
  payments" above).
- **Pricing:** service pricing supports fixed plus units (hourly/per-day) only where required.
- **Media:** storage behind Django's storage abstraction (swappable provider). Images first; video
  is not an MVP priority.
- **Location:** area/locality + pincode + approximate lat/lng; distance computed in the backend.
  No paid maps API.
- **Requirements:** discoverable by relevant creators (category + location/radius). Many creators
  may quote. Accepting a quote moves the requirement to an accepted/converted state. Requirements
  expire.
- **Quotations:** components base / customisation / travel / delivery, extensible; quotes expire.
  No counter-offers/revisions unless the doc requires them.
- **Platform fee:** configurable (never hard-coded), represented explicitly on the order/payment,
  treated as a customer-side order charge for now.
- **Order states:** see "Orders and test payments" above (no complex dispute system).
- **Payments:** provider-independent models; mock/test payment flow allowed; no real settlement
  until a provider is chosen. INR only.
- **Messaging:** polling-based, no WebSockets. Basic detection/flagging of phone numbers and emails
  in messages; no AI moderation. Confirm exact moderation behaviour before implementation.
- **Reviews:** only after a completed order; one customer→creator review per order.
- **Rewards:** not in the first implementation; keep architecture extensible.
- **Admin:** Django Admin only. Complaints: user submits → complaint record → admin manages.
- **Build order:** accounts/roles → creator profile → categories → listings → search/location →
  requirements/quotations → orders → payments → reviews → rewards.

## Tech stack

- **Backend:** Python, Django 6.1, Django REST Framework, PostgreSQL (`backend/`, project `config/`).
  Apps in `backend/apps/`:
  - `core`: `BaseModel` (UUID + timestamps), permissions (`IsEmailVerified`, `IsCreator`,
    `IsApprovedCreator`, `IsOwner`), API exception handler + `DomainError`, dev email backend,
    test runner.
  - `users`: custom `User` (UUID PK; username **and** email unique case-insensitively), login
    by username or email (`backends.py`), JWT (simplejwt + blacklist), email verification,
    password reset, `token_transport.py`.
  - `creators`: `CreatorProfile` + approval lifecycle in `services.py`, admin actions.
  - `catalog`: `Category`, `Listing` + `ProductDetails`/`ServiceDetails`, `ListingImage`;
    rules in `services.py`, public queries (visibility, search, filters, distance) in
    `selectors.py`. Shared image pipeline: `core/images.py`.
  - `requirements` ("I Need…" requests; creator matching in `selectors.py`), `quotations`
    (structured quotes + lines), `messaging` (conversations, messages, contact masking).
    Notification emails: `core/notifications.py` (sent after commit).
  - `orders` (cart, checkout drafts, `Order`/`OrderLine`/`OrderStatusEvent`, lifecycle in
    `services.py`), `payments` (`PlatformFee`, `Payment`, providers in `providers.py`; only the
    test provider exists).
- Business rules live in each app's `services.py`; views and the admin call them.
- **Frontend:** React + TypeScript + Vite, React Router, Axios (`frontend/`). Structure:
  `src/components`, `src/layouts`, `src/pages`, `src/services`, `src/hooks`, `src/types`,
  `src/context` (auth, place), `src/styles`, `src/test`. Only `services/tokenStorage.ts` may
  touch token storage. Lists load through `hooks/useAsync`; Explore keeps filters in the URL.
  Tests: Vitest + Testing Library.
- **Brand:** logo in `frontend/src/assets/brand/` (original + app copy; favicons in `public/`).
  Light theme only, white backgrounds. Colours come from the logo and live as tokens at the top
  of `src/index.css`: navy (`--brand`, text, links, primary buttons) and gold (`--accent`,
  highlights, borders, accent buttons with navy text). Gold is too light for small text on
  white; use `--accent-strong` when gold must be text. Never hard-code colours in components.
- **API:** REST under `/api/v1/`. Health check: `GET /api/v1/health/`. OpenAPI docs at
  `/api/v1/docs/` (open in DEBUG, staff-only otherwise). Errors are
  `{"code", "detail", "errors"?}`.
- **Infra:** local (Vite + Django + Postgres); staging = Render (backend) + Supabase Postgres +
  Vercel (frontend, planned). Production not decided — do not touch production infra/config.

## Architecture rules

- Modular monolith: one Django app per domain area; no microservices.
- Business rules live in explicit service functions/model methods, not scattered in views or
  serializers. Don't duplicate business logic between backend and frontend — backend is the
  authority.
- UUID primary keys for domain models. Money as `Decimal`, INR.
- Proper FK relationships and DB constraints over app-only checks.
- No new dependency without a reason; prefer Django/DRF built-ins.
- No speculative features. Small, reviewable changes.

## Configuration and secrets

- All config via environment variables (`backend/.env`, `frontend/.env`; both gitignored).
  Backend vars are listed (names only) in `backend/.env.example`; empty values mean "use the
  default". Frontend: `VITE_API_URL`.
- `frontend/.env` points at the **staging** API. For local work, start Vite with
  `VITE_API_URL` overridden (see `.claude/launch.json`) — never run local tests against staging.
- Never commit `.env`, credentials, passwords, or keys — including in code comments. Never print
  secret values in output.
- `backend/staticfiles/` is build output (gitignored). Deploys must run
  `python manage.py collectstatic --noinput` (done by `backend/build.sh`).
- Uploaded images: `MEDIA_STORAGE=local` (dev, `backend/media/`, gitignored) or `s3`
  (staging/production, Supabase Storage). Tests use in-memory storage.
- Staging setup, env vars and the deployment checklist: `docs/deployment/staging.md`.

## Development workflow

Understand → Plan → Implement → Test → Review → Commit.

- For any significant feature: inspect existing code, propose the approach (affected backend /
  frontend / DB pieces), **get owner approval**, then implement with tests.
- Branches: feature work → `develop` → staging → testing → `main` → production. Never commit
  directly to `main`.
- Commit only when appropriate/asked. Do not rewrite the project, replace Django/React, change the
  database, or delete working code without justification.

## Commands

```bash
# backend (from backend/, Windows venv)
venv/Scripts/python.exe manage.py runserver
venv/Scripts/python.exe manage.py check
venv/Scripts/python.exe manage.py test --noinput   # uses local Postgres test DB
venv/Scripts/python.exe manage.py makemigrations --check --dry-run
venv/Scripts/python.exe manage.py migrate
venv/Scripts/python.exe manage.py check_user_uniqueness   # read-only, before migrating an existing DB
venv/Scripts/python.exe manage.py seed_categories --dry-run   # then without --dry-run; idempotent
venv/Scripts/python.exe manage.py send_test_email you@example.com   # checks EMAIL_DELIVERY settings
venv/Scripts/python.exe manage.py complete_overdue_orders   # completes delivered orders after 5 days
PYTHONIOENCODING=utf-8 venv/Scripts/python.exe manage.py spectacular --validate --fail-on-warn > /dev/null

# frontend (from frontend/)
npm run dev
npm run test
npm run build
npm run lint
```
