# Plan — Accounts, Roles, Creator Profile & Authentication (Phases 1–2)

Status: **APPROVED (2026-10-02) and IMPLEMENTED — not yet committed.**

Adjustments at approval: (A) landing page shows only built features, no "coming soon";
(B) display-name changes keep the creator approved and are **not** flagged (audit of sensitive
changes is deferred to a later phase), so the `changed_since_review` flag below was dropped;
(C) security hardening included.

Master document references: §13 (creator journey), §14 (one account, many roles), §15 (creator
profile), §26 (trust/verification), §28 (MVP registration/profile), §43 (nobody is permanently a
buyer or seller).

Decisions applied (owner, 2026-10-02): keep `username` and log in with username **or** email;
JWT with the refresh token in localStorage for now, ready to move to an HttpOnly cookie; email
verification required before Become a Creator / ordering / messaging / posting requirements;
console email backend, configurable, no paid provider; Approved = Verified Creator badge;
`is_accepting_orders` boolean; location = area, city, pincode, approximate lat/lng with no street
address; drf-spectacular + Vitest added; **no profile image in this phase** (stays
storage-provider-independent, comes with the media/listings phase); categories not seeded.

---

## 1. User model changes

The existing `users.User` keeps its UUID PK, `username`, `email`, `phone`, `is_email_verified`
and `is_phone_verified`.

| Field | Change |
|---|---|
| `username` | Stays `USERNAME_FIELD`. **Unique case-insensitively** (DB constraint on `Lower("username")`). Stored as typed (case kept for display). New validator: 3–30 chars, letters, digits, `.`, `_`, `-`. **`@` is not allowed**, so a login identifier containing `@` is never ambiguous. |
| `email` | Stays required and unique. Stored **fully lower-cased**, with a DB constraint on `Lower("email")`. |
| `first_name`, `last_name` | Required at registration (name shown to creators). |
| `phone` | Unchanged (optional). Reserved for future phone/OTP login. |
| `is_email_verified` | Set by the verification flow (§3). |
| `is_phone_verified` | Unchanged, unused for now. |

- `REQUIRED_FIELDS = ["email", "first_name", "last_name"]`. The manager normalises email and
  username on create.
- **Customer** has no separate table. Every active user is a Customer (§11 explains Creator).
- **Migration `users/0002`:** adds the two case-insensitive unique constraints and the username
  validator. If existing rows clash (e.g. `Fahad` vs `fahad`), the migration fails safely and
  nothing changes. I'll write a read-only check to run first, so we find out before deploy.
  Existing usernames with `@` (not expected) would keep working by email login.
- New `core.models.BaseModel` (abstract: UUID PK, `created_at`, `updated_at`) for new domain
  models. `User` is not changed to use it.

## 2. Email / username authentication

- **One login field:** `POST /api/v1/auth/token/` with `{"identifier": "...", "password": "..."}`.
- **Resolution rule:** identifier contains `@` → look up by email (case-insensitive). Otherwise
  look up by username (case-insensitive). Implemented once, in a custom auth backend
  `users.backends.UsernameOrEmailBackend` (extends Django's `ModelBackend`). It is used by the API
  **and** by the Django Admin login.
- Security behaviour inherited from `ModelBackend`: inactive users are rejected, and the password
  hasher runs even when no user is found, so response timing doesn't reveal whether an account
  exists.
- Every failure (unknown identifier, wrong password, inactive account) returns the **same**
  generic error: "Invalid username/email or password."
- **Registration:** `username, email, password, first_name, last_name, phone?`. Duplicate
  username/email return field errors. This necessarily tells the user that a name is taken; that's
  acceptable and rate-limited (§19).

## 3. Email verification

- **Token:** Django signed token (`django.core.signing`, salt `users.email-verification`) holding
  `{user_id, email}`. Valid for `EMAIL_VERIFICATION_TIMEOUT` (default 3 days, env-configurable).
  - Contains the email, so it **stops working if the email changes**.
  - Verifying twice is harmless (returns "already verified").
  - No DB table needed. A future phone OTP can be added as a separate method beside it.
- **Flow:** sent automatically on registration. The link goes to the **frontend**
  `{FRONTEND_URL}/verify-email?token=…`, and the frontend POSTs the token to the API. Logged-in
  users can resend, rate-limited.
- **Delivery:** through Django 6.1's `MAILERS` setting (already in `settings.py`). The backend
  class comes from `DJANGO_EMAIL_BACKEND`, defaulting to the console backend. On Render the email
  (including the link) shows in the service logs. A provider can be switched in later with env
  vars only. Emails are sent from `users/emails.py` with plain-text templates.
- **Where it's enforced:** permission class `IsEmailVerified` (§10). In this phase it guards
  **Become a Creator**. The same class will be applied to placing orders, sending messages and
  posting requirements when those phases are built.
- **Manual override:** Django Admin action "Mark email as verified" (§15), for staging testing.

## 4. JWT access token

- Library: **djangorestframework-simplejwt**.
- Lifetime **15 minutes** (`JWT_ACCESS_MINUTES`, env-configurable).
- Sent as `Authorization: Bearer <token>`. The frontend keeps it **in memory only** (never in
  storage).
- Contents: user id, token type, expiry, `jti`. No role/status inside. The frontend reads those
  from `users/me/` so they're never stale (e.g. right after an admin approves a creator).
- Signing key: `DJANGO_JWT_SIGNING_KEY` env, falling back to `DJANGO_SECRET_KEY`. Algorithm HS256.
- ⚠ **Compatibility risk:** simplejwt 5.5.1 officially lists Django ≤ 5.2, and we're on 6.1.
  Step 3 of implementation (§21) runs the full token test suite **first**. If it fails I'll stop
  and report before building a fallback; the API contract wouldn't change.

## 5. JWT refresh token

- Lifetime **7 days** (`JWT_REFRESH_DAYS`).
- **Rotation on:** every refresh returns a new refresh token, and the old one is **blacklisted**
  (`token_blacklist` app). A stolen, already-used refresh token is useless.
- **Transport layer, ready for cookies:**
  - Backend: token views never read or write the refresh token directly. They call
    `users/token_transport.py` (`issue_refresh(response, token)` / `read_refresh(request)`).
    MVP has one mode, `body` (the token goes in the JSON). A future `cookie` mode
    (`HttpOnly; Secure; SameSite=Lax`, scoped to the auth path) is a change to that one module
    plus a setting (`AUTH_REFRESH_TRANSPORT`).
  - Frontend: only `services/tokenStorage.ts` knows where the refresh token lives. The interface is
    `getRefresh / setRefresh / clear`. MVP implementation: localStorage. Cookie mode later: these
    become no-ops, Axios gets `withCredentials: true`, and nothing else in the app changes.
    **No other file may touch localStorage for auth.**
- Not built (documented only): the cookie mode itself and its CSRF handling. Both arrive when EBSE
  has its own domain.

## 6. Token refresh / expiry handling

- **Reactive refresh:** when an API call returns 401 with code `token_not_valid`, the Axios
  interceptor refreshes **once**, then retries the original request **once**.
- **One refresh at a time:**
  - Within a tab, concurrent 401s share a single refresh promise.
  - **Across tabs**, refresh runs inside a Web Locks API lock (`navigator.locks`), and the latest
    refresh token is re-read from storage inside the lock. Without this, two tabs refreshing with
    the same rotated token would log each other out.
- **App start:** if a refresh token exists, refresh → load `users/me/` → authenticated. Otherwise
  anonymous. Routes wait in a short "loading" state, so protected pages don't flash.
- Refresh fails (expired / blacklisted) → clear tokens → redirect to `/login?next=<current path>`
  with a "Your session expired" message.
- **Cross-tab logout:** a `storage` event clearing the refresh token logs out other tabs.

## 7. Logout

- `POST /auth/logout/` with the refresh token → blacklisted, then 205.
- The frontend **always** clears memory + storage, even if the request fails (offline), and goes
  to the home page.
- The access token stays technically valid until it expires (≤ 15 min) but the client has thrown
  it away. That's the normal JWT trade-off.
- "Log out of all devices" is not in the MVP. It can be added later using the same blacklist
  (blacklist all of a user's outstanding tokens).

## 8. Password hashing

- Django's default **PBKDF2-SHA256 with 1,500,000 iterations** (Django 6.1). Hashes are upgraded
  automatically when Django raises the iteration count. No extra dependency.
  (Argon2 is possible later with `argon2-cffi`, but isn't needed.)
- Existing `AUTH_PASSWORD_VALIDATORS` are kept: similarity to username/email/name, min length 8,
  common-password list, not all digits.
- Validators run on register, password change and password reset confirm.
- Passwords are never logged, returned or stored in plain text anywhere.

## 9. Password reset

- `POST /auth/password/reset/ {email}` → **always 204**, whether or not the account exists (no
  enumeration). Sends a link only to an existing active user.
- Uses Django's `default_token_generator` (uid + token). The token **dies as soon as the password
  changes**. Timeout `PASSWORD_RESET_TIMEOUT` set to **1 hour** (env-configurable; Django's default
  is 3 days).
- Link → `{FRONTEND_URL}/reset-password?uid=…&token=…` → frontend POSTs `uid, token,
  new_password` to `/auth/password/reset/confirm/`.
- After a **reset or change**, all of the user's outstanding refresh tokens are blacklisted, so
  other sessions are signed out. A password change returns fresh tokens so the current session
  stays logged in.

## 10. Authentication & permissions

- `DEFAULT_AUTHENTICATION_CLASSES`: `JWTAuthentication`. `SessionAuthentication` is added only
  when `DEBUG`, for the browsable API. Django Admin uses its own session login (with the username
  **or** email backend).
- **`DEFAULT_PERMISSION_CLASSES` changes from `AllowAny` to `IsAuthenticated`.** Public endpoints
  (health, register, login, refresh, verify, password reset, public creator profile, API schema in
  DEBUG) opt out explicitly.
- Reusable classes in `apps/core/permissions.py`:

| Class | Rule | Used by (now / later) |
|---|---|---|
| `IsEmailVerified` | `user.is_email_verified` | become creator / orders, messages, requirements |
| `IsCreator` | user has a `creator_profile` | `creators/me/*` |
| `IsApprovedCreator` | profile `APPROVED` | — / publishing listings, requirement feed, quotations |
| `IsOwner` | object belongs to `request.user` | object endpoints |

- Business rules are **also** enforced in service functions, not only in views, so the admin or
  scripts can't bypass them.
- "Me" endpoints resolve from `request.user`, never from an id in the URL.
- **Suspension and deactivation are separate:**
  - A suspended creator is still a normal Customer.
  - Blocking a whole account = admin unticks `is_active`. Login then fails, and their refresh
    tokens are blacklisted.

## 11. CreatorProfile lifecycle

New app `apps.creators`. Model `CreatorProfile` (extends `BaseModel`):

| Field | Notes |
|---|---|
| `user` | `OneToOneField(User, PROTECT, related_name="creator_profile")` |
| `display_name` | name/brand (§15), required |
| `slug` | unique, generated from display name, used in public URL `/c/<slug>` |
| `bio` | description (§15) |
| `area`, `city`, `pincode` | public-safe location (§11). Pincode validated as 6 digits. |
| `latitude`, `longitude` | `Decimal(9,6)`, **rounded to 3 dp (~100 m) on save**, never in public API output |
| `service_radius_km` | positive integer, sensible max (e.g. 100) |
| `offers_pickup`, `offers_creator_delivery`, `offers_creator_travel`, `offers_courier` | fulfilment options (§11) |
| `is_accepting_orders` | availability (§13) |
| `approval_status` | see below |
| `submitted_at`, `reviewed_at`, `reviewed_by` (FK staff user, `SET_NULL`), `review_note` | audit |

- Not stored (derived in later phases): rating, completed orders, response rate, starting price.
- `categories` M2M is added in the categories phase. Profile image and portfolio come in the
  media/listings phase.
- No street address anywhere.
- **How lat/lng gets set (no paid maps API):** the onboarding form has a "Use my current location"
  button (browser geolocation, user-approved) and also accepts manual lat/lng. The backend stores
  them rounded. Pincode → coordinate lookup isn't included because it needs an external dataset or
  API; if you want it, it's a later decision.

**Statuses:** `DRAFT → PENDING_REVIEW → APPROVED` · `PENDING_REVIEW → REJECTED → (edit) →
PENDING_REVIEW` · `APPROVED ⇄ SUSPENDED`.

| Step | Who | Rule |
|---|---|---|
| Become a Creator | verified-email user without a profile | creates profile in `DRAFT` (one per user) |
| Edit | owner | any status except `SUSPENDED` |
| Submit for review | owner | from `DRAFT`/`REJECTED`. Requires display name, bio, area, city, pincode, lat/lng, radius and ≥ 1 fulfilment option, otherwise a 400 listing what's missing. |

- Leaving the Creator role or deleting the profile is not in the MVP (not in the master document).
- All transitions go through `apps/creators/services.py`. Invalid transitions raise
  `InvalidStatusTransition`, which becomes **409**.

## 12. Approval, rejection, suspension

| Action | From | To | Required |
|---|---|---|---|
| approve | `PENDING_REVIEW` | `APPROVED` | — |
| reject | `PENDING_REVIEW` | `REJECTED` | `review_note` (shown to the creator) |
| suspend | `APPROVED` | `SUSPENDED` | `review_note` |
| reinstate | `SUSPENDED` | `APPROVED` | — |

- Each action records `reviewed_by`, `reviewed_at`, and a Django admin log entry.
- **Edits after approval (decision B):** no edit changes the approval status. A creator who
  renames themselves stays approved and public, with no flag. Auditing or re-reviewing sensitive
  profile changes is designed in a later phase.

## 13. Creator availability

- `is_accepting_orders` boolean, default `True`. The creator toggles it on their dashboard. Shown
  on the public profile ("Currently not accepting orders").
- In this phase it is **display only**. The orders/quotations phases will block new orders and
  quotes while it is `False`.

## 14. Verified Creator badge

- Approved = Verified (owner decision). The badge state is derived, not stored:
  `is_verified = approval_status == APPROVED`. Exposed as `is_verified` in `users/me/` and the
  public profile.
- Public profiles exist only for approved creators, so every visible creator shows the badge.
  A suspended creator loses both.
- Frontend: one `VerifiedBadge` component, reused later on listings and search results.

## 15. Django Admin workflow

**Users** (custom `UserAdmin`):
- Lists email, username, name, email-verified, is creator, active, date joined.
- Search by email / username / phone. Filters: verified, active, staff.
- Action "Mark email as verified".
- Deactivating a user (`is_active` off) also blacklists their refresh tokens.

**Creator profiles:**
- Lists display name, user, city, status, submitted at, accepting orders.
- Filters: status, accepting orders, city.
- The **pending queue** is the status filter `PENDING_REVIEW`, ordered oldest first.
- `approval_status` and the audit fields are **read-only** in the edit form. Status changes only
  happen through actions:
  - **Approve**, **Reinstate**: bulk actions.
  - **Reject** and **Suspend**: open a confirmation page with a required note.
- All actions call the service layer.

Admin login works with username or email.

## 16. API endpoints (phase 1–2)

All under `/api/v1/`, JSON.

| Method & path | Access | Request → Response |
|---|---|---|
| `POST auth/register/` | public | `username, email, password, first_name, last_name, phone?` → **201** `{user, access, refresh}`; sends verification email |
| `POST auth/token/` | public | `identifier, password` → `{access, refresh, user}` |
| `POST auth/token/refresh/` | public | `refresh` → `{access, refresh}` |
| `POST auth/logout/` | auth | `refresh` → **205** |
| `POST auth/email/verify/` | public | `token` → `{detail}` (+ updated `user` if logged in) |
| `POST auth/email/resend/` | auth | → **204** (no-op if already verified) |
| `POST auth/password/reset/` | public | `email` → **204** always |
| `POST auth/password/reset/confirm/` | public | `uid, token, new_password` → **204** |
| `POST auth/password/change/` | auth | `current_password, new_password` → `{access, refresh}` |
| `GET users/me/` | auth | user + `is_creator`, `creator_status`, `is_verified_creator` |
| `PATCH users/me/` | auth | `first_name, last_name, phone`. Username/email change not in MVP. |
| `POST creators/me/` | auth + verified email | Become a Creator → **201** profile (DRAFT) |
| `GET / PATCH creators/me/` | creator | own full profile incl. lat/lng, `review_note`, status |
| `POST creators/me/submit/` | creator | → profile (`PENDING_REVIEW`) |
| `GET creators/<slug>/` | public | approved only (else **404**): display name, bio, area, city, radius, fulfilment, accepting orders, `is_verified`. **Never** lat/lng, phone, email, user id. |
| `GET schema/`, `GET docs/` | DEBUG: public; otherwise staff only | OpenAPI schema + Swagger UI (drf-spectacular) |

Code layout per app: `models.py`, `services.py`, `serializers.py`, `views.py`, `urls.py`,
`admin.py`, `tests/`, plus `users/backends.py`, `users/tokens.py`, `users/token_transport.py`,
`users/emails.py`. App URLs are included from `config/urls.py` under `api/v1/`.

## 17. Frontend authentication flow & layout

**Plumbing (`frontend/src/`):**

| File | Role |
|---|---|
| `types/auth.ts`, `types/creator.ts` | API types |
| `services/tokenStorage.ts` | the only place tokens are stored (§5) |
| `services/api.ts` | existing Axios instance + bearer header + refresh-and-retry interceptor (§6) |
| `services/auth.ts`, `services/creators.ts` | API calls |
| `services/errors.ts` | `parseApiError()` (§18) |
| `context/AuthContext.tsx`, `hooks/useAuth.ts` | `user`, `status`, `login`, `register`, `logout`, `refreshUser` |
| `components/RequireAuth.tsx`, `RequireVerifiedEmail.tsx`, `RequireCreator.tsx` | route guards |
| `components/VerifiedBadge.tsx`, `components/EmailVerificationBanner.tsx` | shared UI |
| `layouts/MainLayout.tsx` | header + footer per your demo layout |
| `router.tsx` | React Router routes |

**Pages:**
- `/` Home
- `/login` (identifier + password)
- `/register`
- `/verify-email`
- `/forgot-password`, `/reset-password`
- `/account` (name, phone, change password, resend verification)
- `/become-creator` (explains the creator role → onboarding form → save draft → submit)
- `/creator` (dashboard showing the status: draft, under review, rejected with note, approved,
  suspended; plus the accepting-orders toggle)
- `/c/:slug` (public creator profile)

**Your demo layout:**
- **Header:**
  - EBSE logo
  - Categories, Explore
  - **Become a Creator** (works now; it changes to "Creator Dashboard" once the user has a profile)
  - **Login / Sign Up**, or a user menu when logged in.
- **Home sections built in this phase:**
  - Hero "Everyone Buys. Everyone Sells." + "Find products, creators & services near you"
  - "How EBSE Works"
  - Footer
- **Sections that need later phases** (categories, search + location, popular near you, discover
  creators, "I Need…" posting): see open question A.
- Wording: the master document spells it "Customise" (§9), so the UI uses that, e.g. "Discover →
  Connect → Buy / Customise → Receive".

**Styling:**
- Plain CSS with design tokens (CSS variables) in `index.css` and responsive layout. No UI
  library.
- The current Vite starter page/assets are replaced.

## 18. Error handling

**Backend:**
- Custom DRF exception handler (`core/exceptions.py`). It keeps DRF's familiar shape and adds a
  machine-readable `code`:
  - Field errors: `{"code": "validation_error", "errors": {"email": ["…"]}}`
  - Other errors: `{"code": "invalid_credentials", "detail": "…"}`
- Domain errors map to status codes:
  - `InvalidStatusTransition` → 409
  - missing email verification → 403 `email_not_verified`
  - not a creator → 403 `creator_required`
- Throttled → 429 with `Retry-After`. Unexpected → 500 with a generic message (details only in
  server logs).

**Frontend:**
- `parseApiError()` turns any error into `{message, fieldErrors, code}`. Forms show field errors
  under inputs; other errors appear in a banner.
- 401 is handled by the interceptor. Network failure → "Can't reach EBSE. Check your connection."
- `email_not_verified` → prompt to verify, with a resend button.

## 19. Rate limiting & security

**Throttling:** DRF `ScopedRateThrottle`, with rates in settings:

| Endpoint | Limit |
|---|---|
| login | 10/min per IP |
| register | 5/hour per IP |
| password reset | 5/hour per IP |
| verification resend | 3/hour per user |
| token refresh | 30/min per IP |

- The cache is per-process (LocMem) for now. ⚠ That's fine for staging. Production with several
  workers needs a shared cache (e.g. Redis), to be decided with production infra.
- Behind Render's proxy the real client IP comes from `X-Forwarded-For`. `NUM_PROXIES` is
  env-configurable (default 1 when not DEBUG).

**Other measures:**
- Generic login errors and no account enumeration on password reset (§2, §9).
- Refresh rotation + blacklist. Short access tokens. All sessions revoked on password
  reset/change.
- localStorage XSS exposure is reduced by:
  - never rendering raw HTML
  - no `dangerouslySetInnerHTML`
  - the cookie move planned for when EBSE has its own domain
  - a Content-Security-Policy to add on the Vercel side later
- Private data (lat/lng, phone, email) excluded from public serializers. There's a test for it.
- Tokens, passwords and reset/verify tokens are never logged by app code. *Exception:* the console
  email backend prints verification/reset emails to the logs on staging. That's acceptable for
  staging test accounts, and goes away once a real provider is configured.
- **Proposed small hardening (⚠ open question C):** when not DEBUG, set
  `SECURE_PROXY_SSL_HEADER`, secure CSRF/session cookies and HSTS, and read `ALLOWED_HOSTS` from
  env (default unchanged `*` so staging doesn't break).

## 20. Tests

**Backend** (Django `TestCase` / DRF `APITestCase`, local Postgres test DB):
- Manager & model: username/email normalisation, case-insensitive uniqueness, `@` rejected in
  usernames.
- Login: by username, by email (any case), wrong password / unknown / inactive all give the same
  generic error, admin login with email.
- JWT: access works, expired access rejected, refresh rotates, old refresh blacklisted, logout
  blacklists, password change/reset revokes old refresh tokens.
- Email verification: valid, expired, tampered, email-changed, already verified, resend throttled.
- Password reset: no enumeration, valid confirm, reused/expired token rejected, validators applied.
- Permissions: default authenticated, unverified user blocked from Become a Creator.
- Creator: create once only; edit; submit with missing fields; every allowed/forbidden transition
  (409); admin actions incl. required notes; edits after approval keep approval; public profile 404
  unless approved; public output never contains private fields; user A can't access user B.
- Error format and throttling (429) on login.

**Frontend** (Vitest + Testing Library + jsdom, dev-only):
- `tokenStorage`
- interceptor (refresh + retry once; one refresh for concurrent 401s; logout on refresh failure)
- `parseApiError`
- route guards redirect correctly
- login form shows field and generic errors

Manual end-to-end: register → verification link from console → verify → become creator → submit
→ approve in admin → public profile shows Verified badge → toggle accepting orders → logout.

## 21. Implementation order (after approval)

1. `core`: `BaseModel`, permissions, exception handler. **Settings**: auth/permission classes,
   throttles, `MAILERS` from env, `FRONTEND_URL`, JWT settings.
2. `users`: username validator, constraints, migration (+ pre-check script), manager,
   username-or-email backend, admin.
3. **JWT spike:** install simplejwt + blacklist, token/refresh/logout endpoints, run the token
   tests **first** (Django 6.1 compatibility gate).
4. `users`: register, me, email verification, password reset/change, emails, tests.
5. `creators`: model, migration, services/state machine, admin actions, API, tests.
6. drf-spectacular schema/docs.
7. Frontend: Vitest setup, tokenStorage, api/interceptor, auth context, guards, layout + home
   shell, auth pages, creator pages, tests.
8. `backend/.env.example` (names only), update `CLAUDE.md` (env vars, commands, new apps).
9. Validation: `manage.py check`, `makemigrations --check`, backend tests, `npm run lint`,
   `npm run test`, `npm run build`, manual walkthrough, self code review.
10. **No commit** until you say so.

**New dependencies:**
- Backend: `djangorestframework-simplejwt`, `drf-spectacular`
- Frontend (dev only): `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/jest-dom`,
  `@testing-library/user-event`
- Versions are checked for compatibility with Django 6.1 / Vite 8 during implementation.

**New env vars** (names only, documented in `.env.example`): `DJANGO_EMAIL_BACKEND`,
`DEFAULT_FROM_EMAIL`, `FRONTEND_URL`, `DJANGO_JWT_SIGNING_KEY` (optional),
`EMAIL_VERIFICATION_TIMEOUT`, `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS`, `NUM_PROXIES`, and
`DJANGO_ALLOWED_HOSTS` if C is approved.

## 22. Resolved questions

- **A. Home page:** hide sections for unbuilt features (no "Coming soon"). Built now: header,
  branding, hero, Login/Sign Up, Become a Creator, How EBSE Works, footer.
- **B. Display-name changes:** creator stays approved; no flag. Sensitive-change audit is a later
  phase.
- **C. Security hardening:** included (env `ALLOWED_HOSTS`, proxy-aware HTTPS, secure cookies,
  opt-in SSL redirect/HSTS, staging-safe defaults).
