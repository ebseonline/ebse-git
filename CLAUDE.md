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
- **Launch city:** not finalised. **Categories:** parent/child tree in the data model; simple UI.
  Initial proposed set is in `docs/` and still needs approval before seeding.
- **Accounts:** one `User` account. Every user is a Customer. "Become a Creator" creates a
  `CreatorProfile` linked to the same user. No separate buyer/seller account systems.
- **Auth:** username **or** email + password (single `identifier` login field; both unique,
  case-insensitive). Keep `phone` / `is_phone_verified` for future OTP. JWT for the SPA
  (frontend and API are on different domains) with rotating refresh tokens. Refresh token lives in
  localStorage for MVP behind one storage module, designed to move to an HttpOnly cookie once
  EBSE has its own domain.
- **Email verification** is required before: becoming a Creator, placing an order, sending
  messages, posting an "I Need…" requirement. Email delivery is env-configurable; console backend
  for dev/staging, no paid provider yet.
- **Verified Creator badge** = creator approved by admin. `is_accepting_orders` boolean =
  availability. Creator location = area, city, pincode, approximate lat/lng; no street address.
- **Tooling:** drf-spectacular for API docs; Vitest for frontend tests.
- **Creator approval:** admin-controlled approval status. Creators cannot publish offerings until
  approved. No government-ID/KYC yet.
- **Listings:** documented types are the model. Customisation is a capability/option of a
  product, not a separate product copy. Keep extensible.
- **Cart/orders:** cart + multi-item orders; architecture must allow items from multiple creators.
  Flag payment/settlement complexity of multi-creator checkout before building payments.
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
- **Order states:** documented lifecycle + cancelled/refund/dispute states (no complex dispute
  system). Completion is confirmed by the customer, with creator/admin handling — final rules to be
  confirmed before implementation.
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
- Business rules live in each app's `services.py`; views and the admin call them.
- **Frontend:** React + TypeScript + Vite, React Router, Axios (`frontend/`). Structure:
  `src/components`, `src/layouts`, `src/pages`, `src/services`, `src/hooks`, `src/types`,
  `src/context` (auth), `src/test`. Only `services/tokenStorage.ts` may touch token storage.
  Tests: Vitest + Testing Library.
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
  `python manage.py collectstatic --noinput`.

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
venv/Scripts/python.exe manage.py spectacular --validate --fail-on-warn > /dev/null

# frontend (from frontend/)
npm run dev
npm run test
npm run build
npm run lint
```
