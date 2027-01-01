# EBSE — Staging Deployment (Render + Supabase + Vercel)

How to get the Accounts and Catalog features working online for review. Nothing here has been
done to staging yet: every step below needs the owner's go-ahead.

| Part | Where | Notes |
|---|---|---|
| API (Django) | Render web service | Root directory `backend` |
| Database | Supabase PostgreSQL | Existing staging database |
| Uploaded images | Supabase Storage bucket | S3-compatible; survives Render redeploys |
| Emails | Brevo (HTTPS API) | Render's free plan blocks SMTP, so Gmail SMTP can't be used there |
| Web app (React) | Vercel | Root directory `frontend` |

Local development: local Postgres, images in `backend/media/`, no storage keys. Email locally is
either printed to the `runserver` log (default) or sent through Gmail SMTP with an app password
(`EMAIL_DELIVERY=smtp`, see `backend/.env.example`).

---

## 1. One-time setup

### 1.1 Supabase Storage (images)

1. Supabase dashboard → **Storage** → **New bucket**.
   - Name: e.g. `ebse-media`
   - **Public bucket: ON** (listing photos are public; the API never stores private files there)
   - Optional limits: max file size 5 MB; allowed types `image/jpeg`.
2. Storage → **Settings** → **S3 Connection**: enable it and note the **Endpoint** and **Region**.
3. In the same place, **New access key**. Copy the access key ID and the secret (shown once).

Values you now have:

| Render variable | Value |
|---|---|
| `MEDIA_STORAGE` | `s3` |
| `MEDIA_S3_BUCKET` | the bucket name, e.g. `ebse-media` |
| `MEDIA_S3_ENDPOINT_URL` | `https://<project-ref>.supabase.co/storage/v1/s3` |
| `MEDIA_S3_REGION` | the region shown next to the endpoint, e.g. `ap-south-1` |
| `MEDIA_S3_ACCESS_KEY_ID` | the access key ID |
| `MEDIA_S3_SECRET_ACCESS_KEY` | the secret |
| `MEDIA_PUBLIC_DOMAIN` | `<project-ref>.supabase.co/storage/v1/object/public/<bucket>` (no `https://`) |

If `MEDIA_STORAGE=s3` and any of these is missing, the API refuses to start and names the
missing variable. That is deliberate: it can't silently fall back to disk and lose images.

Until `MEDIA_STORAGE=s3` is set, the deployed API refuses photo uploads ("Photo uploads aren't
available right now"): Render's disk is wiped on every deploy and restart, and nothing serves
files from it. Photos uploaded before the switch are gone; creators remove them and upload again.

Every deploy runs `python manage.py check_media_storage`: it saves a tiny image, opens it at its
public address and deletes it. Look for "OK: photos can be uploaded and opened." in the Render
deploy log; otherwise it says what to fix. It never blocks the deploy.

### 1.2 Brevo (emails)

Verification, password-reset and notification emails. Free plan: 300 emails a day.

1. Sign up at brevo.com with the EBSE mailbox (`ebseonline.in@gmail.com`).
2. **Senders, Domains & Dedicated IPs → Senders → Add a sender**: name `EBSE`, email
   `ebseonline.in@gmail.com`. Confirm it with the code Brevo emails to that mailbox.
3. **SMTP & API → API keys → Generate a new API key** (name e.g. `ebse-staging`). Copy it; it is
   shown once. Never commit it or paste it in chat.
4. If sending later fails with HTTP 401 mentioning an unrecognised IP address: **Security →
   Authorised IPs** and turn off IP blocking (Render's outgoing IPs change).

Until EBSE has its own domain, Brevo replaces the Gmail sender address with one of its own
domains (it can't authenticate gmail.com). Emails still arrive, show "EBSE" as the name, and
replies go to `EMAIL_REPLY_TO`. Once a domain is bought, authenticate it in Brevo (DNS records)
and change `DEFAULT_FROM_EMAIL` to e.g. `EBSE <no-reply@<domain>>`.

| Render variable | Value |
|---|---|
| `EMAIL_DELIVERY` | `brevo` |
| `BREVO_API_KEY` | the API key from step 3 |
| `DEFAULT_FROM_EMAIL` | `EBSE <ebseonline.in@gmail.com>` |
| `EMAIL_REPLY_TO` | `ebseonline.in@gmail.com` |

If `EMAIL_DELIVERY=brevo` and the key or sender is missing, the API refuses to start and names
the missing variable.

### 1.3 Render (API) environment variables

Existing variables stay as they are (`DB_*`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`).
Add:

| Variable | Value | Required |
|---|---|---|
| `DJANGO_CORS_ALLOWED_ORIGINS` | the Vercel URL, e.g. `https://ebse.vercel.app` (comma-separate more) | Yes |
| `FRONTEND_URL` | the same Vercel URL (used in email links) | Yes |
| `MEDIA_*` (7 variables) | from 1.1 | Yes |
| `EMAIL_DELIVERY`, `BREVO_API_KEY`, `DEFAULT_FROM_EMAIL`, `EMAIL_REPLY_TO` | from 1.2 | Yes |
| `DJANGO_ALLOWED_HOSTS` | the Render host, e.g. `ebse-api-staging.onrender.com` | Recommended |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://<render-host>` (for Django Admin) | Recommended |
| `DJANGO_JWT_SIGNING_KEY` | a long random string | Optional |

`DJANGO_SECRET_KEY` must be a long random value on staging.

Vercel preview deployments get a different URL for each branch. Only origins listed in
`DJANGO_CORS_ALLOWED_ORIGINS` can call the API, so review on the main staging URL or add the
preview URL.

### 1.4 Render build and start commands

| Setting | Value |
|---|---|
| Root Directory | `backend` |
| Build Command | `./build.sh` |
| Start Command | `gunicorn config.wsgi:application` (keep the existing one if it already works) |

`build.sh` installs requirements, runs `collectstatic`, and runs `migrate`. It stops the deploy
on any error. It does **not** seed categories.

### 1.5 Vercel (web app)

| Setting | Value |
|---|---|
| Root Directory | `frontend` |
| Framework Preset | Vite (also declared in `frontend/vercel.json`) |
| Build Command / Output | `npm run build` / `dist` |
| Environment variable | `VITE_API_URL` = `https://<render-host>/api/v1` (no trailing slash) |

`VITE_API_URL` is read when the site is **built**. After changing it, redeploy.
`vercel.json` sends every path to the app, so reloading `/explore` or opening a shared listing
link works.

---

## 2. First deployment, in order

1. **Code:** merge `feature/accounts-and-roles`, then `feature/catalog-listings`, into `develop`
   and push (owner approval needed).
2. **Check the staging database before migrating** (read-only). Run from a machine whose
   environment points at the staging database, or from a Render shell:
   ```bash
   python manage.py check_user_uniqueness
   python manage.py showmigrations users creators catalog
   ```
   - `check_user_uniqueness` must end with `OK`. If it errors with a missing `username` column,
     stop: the staging `users` table was created from the wrong migration file and needs a
     fix before deploying.
3. **Set the Render variables** (1.3) and the build command (1.4).
4. **Deploy the API.** The build runs the migrations:
   `users.0002`, `token_blacklist.*`, `creators.0001–0002`, `catalog.0001`,
   `requirements.0001`, `quotations.0001–0002`, `messaging.0001–0003`. All of them only add
   tables, columns or constraints; none deletes or rewrites existing data.
5. **Seed categories** against staging, dry run first:
   ```bash
   python manage.py seed_categories --dry-run   # first line prints "Database: <name> on <host>"
   python manage.py seed_categories
   ```
   Check the first line names the staging database before running without `--dry-run`.
   Running it again is safe (it reports `0 new`).
6. **Deploy the web app** on Vercel with `VITE_API_URL` set.
7. **Create a staff user** if staging has none (`python manage.py createsuperuser`), using a new
   password that has never been committed anywhere.

Render's free plan has no shell. In that case run the commands in steps 2, 5 and 7 from your own
machine with the staging `DB_*` values exported for that terminal only. Don't put staging
credentials in `backend/.env`.

---

## 3. Verification checklist (do these on the staging URLs)

API:
- [ ] The web app says "Can't reach EBSE"? Render's free service sleeps after about 15 minutes
      without visitors, and Render's edge can then answer the web app with a 429 browser check it
      can't pass. Open `https://<render-host>/api/v1/health/` in a browser tab, wait for
      `status: ok`, then reload the web app. A paid Render instance doesn't sleep.
- [ ] `GET https://<render-host>/api/v1/health/` returns `status: ok`.
- [ ] `GET https://<render-host>/api/v1/categories/` returns the 12 top-level categories.
- [ ] `https://<render-host>/admin/` loads with styling and you can log in.

Accounts (web app):
- [ ] Register a user with a real inbox. The "Confirm your EBSE email address" email arrives
      (check spam the first time); the button opens the Vercel URL and verifies the account.
      If it doesn't arrive, the Render logs show the reason ("Failed to send … email").
- [ ] "Forgot password" sends the reset email; the link sets a new password once.
- [ ] Submit a creator profile: staff users get "Creator profile to review". Approve it in
      Django Admin: the creator gets "Your creator profile is approved".
- [ ] Log out, log in with the email, reload the page: still logged in.

Creator and listings:
- [ ] Become a Creator, submit, approve in Django Admin → Verified Creator badge.
- [ ] A user who is not an approved creator opens `/creator/listings/new/product` → sent to the
      right step. Calling `POST /api/v1/creators/me/listings/` directly as that user returns 403.
- [ ] Create a product, add two photos, publish. It appears on Home, Explore and its own page.
- [ ] Create a service with "Online / remote", publish without a photo.
- [ ] Image URLs start with `https://<project-ref>.supabase.co/storage/v1/object/public/…` and
      the files are visible in the Supabase bucket under `listings/<listing-id>/`.

Requests, quotations and messages (use two accounts, e.g. two browsers):
- [ ] Customer: on a customisable product, "Customise this" → send. The creator gets the
      request in Requests and in Messages; the email appears in the Render logs.
- [ ] Customer: post a general "I Need…" request near the creator. It appears in the
      creator's Requests with an approximate distance.
- [ ] Creator: send a quotation (several lines). Customer sees it on the request and in
      Messages, with the unread badge in the header; accept it. The request shows
      "Quotation accepted" and the creator is emailed.
- [ ] A message containing a phone number shows "[contact details hidden]" to both sides;
      Django Admin › Messages (filter "contains contact info") shows the original.
- [ ] Creator: add a profile photo and portfolio photos (stored in the Supabase bucket);
      they show on the public profile.

**Image persistence (the reason for object storage):**
- [ ] Note a listing's image URL. In Render, click **Manual Deploy → Clear build cache & deploy**.
      After the deploy, the same URL still loads and the listing still shows its photos.

Discovery:
- [ ] Search, the Products/Services tabs, category filter, price filter and sorting work.
- [ ] Location: choose the city → results filter. "Use my current location" asks for permission
      and shows "about N km away".
- [ ] Suspend the creator in Django Admin → their listings disappear from Explore and their
      pages return "not found". Reinstate → they come back.
- [ ] Remove a listing in Django Admin with a reason → hidden publicly; the creator sees the
      reason under My listings.
- [ ] Reload `/explore` and a listing page directly in the browser (no 404 from Vercel).
- [ ] Repeat the main flow on a phone.

---

## 4. Not verifiable without staging access

These were tested locally as far as possible, but can only be confirmed online:

1. **Brevo delivery with the real API key** (the code is tested against a mocked Brevo API;
   Gmail SMTP was tested for real locally).
2. **Supabase Storage with real credentials.** Locally verified: the storage backend loads on
   Django 6.1, builds the correct public URLs, and sends path-style, signed uploads without
   checksum headers to a stand-in endpoint. Not verified: the real bucket accepting them.
3. **Images surviving a Render redeploy** (checklist above).
4. **CORS and login between the real Vercel and Render domains.**
5. **Migrations on the staging database**, including whether its `users` table has the
   `username` column (step 2).
6. **Vercel build and routing** with the real project settings.

## 5. Rolling back

- Web app: redeploy the previous Vercel deployment.
- API: redeploy the previous commit on Render. The new tables stay in the database unused; no
  existing table loses data, so no database restore is needed.
- Categories: nothing to undo; they can be hidden with "active" off in Django Admin.
