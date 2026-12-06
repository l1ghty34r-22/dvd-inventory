# NeverDisc

Keep track of the DVDs, Blu-rays and 4K discs you own. Add films and TV shows by searching, or
a whole shelf at once from one photo of the spines; see them on a shelf, click any case for the story and cast, and see what
your collection says about you.

**Stack:** FastAPI, SQLAlchemy, Alembic, PostgreSQL, React, TypeScript, Vite, TanStack Query, Docker,
GitHub Actions.

## What's in it

- **Home page** explaining the app, with separate **Log in** and **Create account** pages.
- **Try the demo** (home page and log-in page): opens a fresh demo account with a sample shelf of
  16 films and TV shows, no sign-up. Each click gets its own account, so visitors never see each
  other's changes. Demo accounts can't change email, password or two-factor, get 3 photos a day,
  and are deleted after 24 hours (old ones are cleared out whenever a new demo starts; see
  `app/demo.py`).
- **Collection:** your discs on a shelf, searchable by title. Click a case for the
  poster (with a DVD / Blu-ray / 4K ribbon), story, cast, and **Your copy** (format, where it
  is, condition), which save as you change them. The bin removes a disc.
- **Add a DVD:** search films and TV shows and pick the format (DVD, Blu-ray, 4K Ultra HD) as
  you add; a title's page also takes condition and shelf. Or tap the camera and photograph a
  row of spines: every title it reads is listed with its poster and format to check, then
  **Add all**. Everything added shows on the right, with Undo.
- **Explore:** a whole page for adding discs. Browse what's trending or search films and TV
  shows; each cover shows if it's already on your shelf, opens the story and cast, and has an
  Add button (pick DVD, Blu-ray or 4K). Or photograph a shelf. On the right, a wooden bookcase
  fills up with everything you add, with Undo; on phones it's a sheet that slides up from a bar
  at the bottom.
- **Profile:** your picture and bio, and the headline numbers: discs, films, TV shows, hours of
  film, added this month.
- **Settings** (account menu, top right): picture and bio, email, password, two-factor
  authentication, and Delete account.
- **Privacy policy** at `/privacy`.

### Accounts and security

- New accounts **confirm their email** with a link before they can log in. Changing your email
  sends the link to the new address; it only changes once that's clicked.
- **Forgot password?** emails a one-time link (1 hour). Resetting signs out every device.
- **Two-factor authentication** with any authenticator app (Google Authenticator, Microsoft
  Authenticator, 1Password, Authy...), plus 8 one-time recovery codes.
- **5 wrong passwords or codes in a row lock the account for 15 minutes.** A reset by email
  unlocks it.
- A new password can't be the same as the current one. Changing it signs out other devices.
- **Delete account** removes the account and everything in it.
- Passwords are bcrypt-hashed; email links and recovery codes are stored only as hashes.

## Run it

You need Docker.

```bash
docker compose up --build
```

- App: http://localhost:5173
- API docs (Swagger): http://localhost:8000/docs

Without Docker, the backend uses a local SQLite file:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head      # create or update the database
uvicorn app.main:app --reload
```

```bash
cd frontend
npm install
npm run dev
```

In development, emails (confirmation, password reset) aren't sent: they're printed in the
backend's log, link included.

## Settings

Copy `.env.example` to `.env` (never commit the real one) and fill in what you need.

| Variable | What it's for |
| --- | --- |
| `TMDB_API_KEY` | Film and TV search, covers, cast. Free from [TMDB](https://www.themoviedb.org/settings/api). Without it you type titles in by hand. |
| `SECRET_KEY` | Signs logins. A long random string; the app won't start in production without one. |
| `DATABASE_URL` | PostgreSQL in production. Defaults to a local SQLite file. |
| `APP_URL` | The site's public address, used in email links, e.g. `https://dvd-inventory.onrender.com`. Required in production. |
| `MAIL_FROM` | Who emails are from, e.g. `NeverDisc <you@gmail.com>`. |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN` | Send email as your Gmail through Google's API (see below). |
| `ANTHROPIC_API_KEY` | Optional. Turns on adding discs from a photo (Claude reads the spines). Every photo is billed to this key. |
| `PHOTO_SCAN_MODEL` | The Claude model that reads photos. Default `claude-opus-5-5`; `claude-haiku-5-5` is much cheaper. |
| `PHOTO_SCANS_PER_DAY` | Photos each user may send in 24 hours. Default 20. |
| `DEMO_ENABLED` | The "Try the demo" button. Default on. |
| `DEMO_PHOTO_SCANS` | Photos a demo account may send in 24 hours. Default 3. |
| `PHOTO_SCAN_WORKERS` | Photos read at the same time; more wait in a queue. Default 2. |
| `RATE_LIMITS_ENABLED` | Limits per IP address and per user (see below). Default on. |
| `CLIENT_IP_HEADER` | Optional: the header your host puts the visitor's real IP address in, e.g. `CF-Connecting-IP`. |

### Sending email

Production needs one way of sending email, or sign-up and password reset are refused. They're
tried in this order:

| Variables | When to use it |
| --- | --- |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN` | **Recommended without your own domain.** HTTPS, so it works on Render's free plan, and Google signs the mail so it passes Gmail's checks. |
| `BREVO_API_KEY` | Brevo's web API. Needs your own domain (it can't send as `@gmail.com`). |
| `RESEND_API_KEY` | Resend's web API. Needs your own domain. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | Plain SMTP. Not on Render's free plan, which blocks mail ports ("Network is unreachable"). |

If an email doesn't arrive, the server log says why: look for "Could not send the password
reset email" or "Could not send the email confirmation".

#### Setting up the Gmail API

1. In [Google Cloud Console](https://console.cloud.google.com/) create a project, open
   **APIs & Services > Library**, find **Gmail API** and click **Enable**.
2. Open **Google Auth Platform**: **Get started**, app name `NeverDisc`, your Gmail as support
   and contact email, audience **External**.
3. In **Branding**, set the home page to your site and the privacy policy to `<site>/privacy`.
4. In **Audience**, click **Publish app** (in "Testing" the token stops working after 7 days).
5. In **Clients**, **Create client**, type **Desktop app**, and copy the Client ID and secret.
6. On your computer: `cd backend` then `.venv\Scripts\python scripts\gmail_token.py`. Paste the
   ID and secret and approve in the browser (on "Google hasn't verified this app" click
   **Advanced > Go to NeverDisc**). It prints the three `GMAIL_*` values and can send a test
   email.
7. Put those three values on the server.

The token can only send email. Changing your Google password revokes it: run the script again.

### Adding discs from a photo

Tap the camera in **Add a DVD** and take (or pick) a photo of a row of spines, or a cover. The
browser shrinks it to at most 2048 px and sends it to the server, which asks Claude (through the
Anthropic API) to list every title it can read, with the format when the case shows it (Blu-ray
band, 4K logo). Each title is searched on TMDB and the most likely match picked: an exact title
beats a partial one, and the right kind (film or TV) and a year printed on the case help. You
review the list (tick boxes, format, **Not this one?** for other matches; titles already on your
shelf start unticked) and add them all in one go.

- **Cost:** every photo is billed to the server's Anthropic key, whoever sends it. Each user gets
  `PHOTO_SCANS_PER_DAY` photos per 24 hours (default 20); a photo that fails to be read doesn't
  count. Also set a monthly spend limit in the Anthropic Console as a backstop.
- **Privacy:** the photo isn't stored; only the time of each scan is kept, for the allowance.
- Without `ANTHROPIC_API_KEY` the camera button is hidden and everything else works.

## Deploy

The root `Dockerfile` builds one image that serves both the frontend and the API.

1. Create a PostgreSQL database (for example on [Neon](https://neon.com)) and copy its
   connection string.
2. Create a web service from this repository on a Docker host (for example
   [Render](https://render.com)) using the root `Dockerfile`.
3. Set `DATABASE_URL`, `SECRET_KEY`, `TMDB_API_KEY`, `APP_URL`, `MAIL_FROM` and a way of sending
   email (see above). Health check path: `/api/health`.

The image runs `alembic upgrade head` before starting the server, so every deploy migrates the
database first (see below).

## Database migrations

The schema is managed with [Alembic](https://alembic.sqlalchemy.org/). The app never changes it
by itself: on startup it only checks the database is on the latest migration, and refuses to
start if not.

```bash
cd backend
alembic upgrade head                              # bring the database up to date
alembic revision --autogenerate -m "add rating"   # after changing app/models.py
alembic downgrade -1                              # undo the last migration
alembic current                                   # which migration the database is on
```

Read every generated file in `migrations/versions/` before committing it: autogenerate can't
tell a renamed column from a dropped one and a new one.

- **Safe with several instances.** On PostgreSQL, migrations take an advisory lock, so copies of
  the app starting at the same time take turns, and each migration runs in one transaction.
- **Existing databases.** The first migration (`0001`) creates every table on an empty database,
  and adopts a database made before Alembic: it only adds what is missing and keeps the data,
  so `alembic upgrade head` is all an old database needs.
- **Checked in CI** on PostgreSQL: upgrade from empty, downgrade to empty, upgrade again, then
  `alembic check` fails the build if the models and the migrations disagree. The pytest suite
  does the same on SQLite and covers adopting old databases.

## Performance

Measured on PostgreSQL 16 with 330,000 titles and a 20,000-disc shelf (`EXPLAIN ANALYZE`):

| What | How | Time |
| --- | --- | --- |
| A page of the shelf | Keyset paging: "the 60 discs after this one", through the `(user_id, added_at, id)` index (migration `0002`). Page 300 costs the same as page 1, and a disc added meanwhile doesn't shift the next page. | 0.15 ms, any page |
| Searching titles for part of a name | `ILIKE '%matrix%'` through a `pg_trgm` GIN index on `movies.title` (migration `0003`). `%` and `_` typed in the search are matched literally. | 1.7 ms (76 ms reading every title) |
| Profile numbers | Two `COUNT ... FILTER` / `SUM` queries in the database, nothing counted in Python. | under 1 ms |

The Profile numbers aren't cached on the server: they are two indexed counts, the browser
(TanStack Query) already keeps them per user and refetches only after a disc is added or
removed, and a server-side cache would go stale with more than one copy of the app running.

On a small table PostgreSQL may read every title rather than use the trigram index: that is
the planner judging a full read of a few MB to be as cheap. It switches to the index as the
table grows.

## Scaling without extra services

Everything below runs on the app and its one PostgreSQL database, so it works on a free plan.
Each piece sits behind a small interface (`Cache`, `Limiter`, `Runner`) with a database version
today; moving to Redis means writing one class each, with no change to the routes.

- **TMDB** (`tmdb.py`, `cache.py`). One shared HTTP connection pool instead of a new connection
  per call, and answers cached in the `api_cache` table: trending and searches for an hour,
  a title's details for a day. Measured against the real TMDB: a first search 226 ms, the next
  (reused connection) 91 ms, a repeat from the cache 1 ms. A cache failure is just a miss.
- **Photo scans as background jobs** (`photo_jobs.py`). Reading a photo takes 10 seconds or
  more, so the upload doesn't wait for it: it saves a job and answers **202** with its id in
  about 30 ms; a small pool of worker threads, separate from the ones serving web requests, reads
  the photo; the browser asks for the result every 1.5 seconds. A burst of photos queues up
  instead of tying up the server. A job lost to a restart is reported failed after 5 minutes,
  and failed jobs don't use up the daily allowance.
- **Rate limits** (`ratelimit.py`), counted in the `rate_limits` table with one atomic upsert per
  request, so every copy of the app shares the counts (50 simultaneous requests counted exactly
  1 to 50 on PostgreSQL). Over the limit: **429** with `Retry-After`.

| Limit | Per | Allowed |
| --- | --- | --- |
| Sign up | IP address | 10 an hour |
| Log in | IP address, and per email | 30 / 10 per 5 minutes (on top of the account lock) |
| Forgot password, resend confirmation | IP address | 10 per 15 minutes |
| Using a link from an email | IP address | 30 per 15 minutes |
| Changing email, password, two-factor, deleting the account | user | 10 per 15 minutes |
| Searching titles / trending | user | 120 / 60 a minute |
| Sending photos | user | 10 per 10 minutes (and 20 a day) |
| Starting a demo | IP / everyone | 5 an hour / 200 a day |

Per-address limits are generous on purpose: people on one network (an office, a phone carrier)
can share an address. The visitor's address is taken from `CLIENT_IP_HEADER` if set, then
Cloudflare's header, then the rightmost public address in `X-Forwarded-For`; the leftmost one
is whatever the visitor sent, so it is never trusted.

## Tests and lint

```bash
cd backend
pytest
ruff check .
```

```bash
cd frontend
npm run build   # type-checks, then builds
```

GitHub Actions runs both on every push.

## Project layout

```
backend/
  alembic.ini          Alembic settings (the database address comes from DATABASE_URL)
  migrations/
    env.py             runs migrations, with a lock on PostgreSQL
    versions/          one file per schema change, 0001 first
  app/
    main.py            app setup, routers, serves the built frontend
    config.py          settings from environment variables
    database.py        engine, session, and the startup check that migrations have run
    models.py          User, Movie, InventoryItem, Avatar, PasswordReset, EmailVerification, ...
    schemas.py         request and response shapes
    deps.py            current-user dependency
    security.py        password hashing, JWT
    lockout.py         locking an account after repeated wrong attempts
    two_factor.py      authenticator codes (TOTP), QR code, recovery codes
    links.py           one-time email links: hashing, expiry, the site address
    emails.py          the emails NeverDisc sends (HTML and plain text)
    mailer.py          sending email: Gmail API, Brevo, Resend or SMTP
    tmdb.py            TMDB client (films and TV): one shared connection pool, cached answers
    cache.py           key-value cache with expiry, in the database (Redis-shaped interface)
    ratelimit.py       limits per IP address and per user; working out the visitor's IP
    photo_scan.py      reading titles off a photo of spines (Claude), matching them on TMDB
    photo_jobs.py      photo scans as background jobs: queue, worker threads, results
    catalog.py         TMDB titles as API results, with how many copies you own
    demo.py            "Try the demo" accounts: the sample shelf, and clearing out old ones
    users.py           deleting a user and everything that belongs to them
    routers/
      auth.py          sign-up, log-in, me, change email and password, two-factor
      account.py       email confirmation, delete account
      password_reset.py
      profile.py       bio and profile picture
      inventory.py     your discs, stats, profile breakdown
      movies.py        TMDB search, photo scanning, title pages
  scripts/
    gmail_token.py     one-time helper to get the Gmail API token
  tests/               pytest, on in-memory SQLite
frontend/
  public/              favicon (sparkle), Collection disc icon, email logo
  src/
    api.ts             typed API client
    auth.tsx           login state
    router.tsx         small history-based router (no dependency)
    imageResize.ts     shrinks photos and profile pictures before upload
    pages/             Home, Login, Signup, ForgotPassword, ResetPassword, VerifyEmail,
                       Privacy, Dashboard (CollectionTab, ExploreTab, ProfileTab), Settings
    components/        SiteHeader, AccountMenu, AddDvdDialog, PhotoReview, DvdCase,
                       TitleDetailsDialog, TitleInfo, Avatar, StatTiles, usePhotoScan, ...
    index.css          imports the style files below, in order
    styles/            base, layout, home, auth, collection, add-dialog, explore, details, settings
```

## API

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/auth/register` | Create an account and email a confirmation link |
| POST | `/api/auth/verify-email` | Confirm an email from its link; returns a login token |
| POST | `/api/auth/resend-verification` | Send a new confirmation link (same answer for any email) |
| POST | `/api/auth/demo` | Start a fresh demo account with a sample shelf; returns a login token |
| POST | `/api/auth/login` | Log in (OAuth2 password form, plus `otp` when two-factor is on) |
| GET | `/api/auth/me` | Current user |
| POST | `/api/auth/forgot-password` | Email a one-time reset link (same answer for any email) |
| POST | `/api/auth/reset-password` | Set a new password with the link's token |
| POST | `/api/auth/email` | Change email: sends a link to the new address (needs the password) |
| POST | `/api/auth/password` | Change password; signs out other devices, returns a new token |
| POST | `/api/auth/2fa/setup` | Start two-factor set-up: secret and QR code (needs the password) |
| POST | `/api/auth/2fa/enable` | Confirm with a code; returns the recovery codes once |
| POST | `/api/auth/2fa/disable` | Turn two-factor off (password and a code) |
| POST | `/api/auth/delete-account` | Delete the account and everything in it (password, and a code if 2FA is on) |
| PATCH | `/api/auth/profile` | Set your bio (up to 300 characters) |
| PUT | `/api/auth/avatar` | Upload a profile picture (JPEG, PNG, WebP or GIF, 2 MB max) |
| DELETE | `/api/auth/avatar` | Remove your profile picture |
| GET | `/api/avatars/{key}` | A profile picture (random, unguessable key; cached) |
| GET | `/api/inventory` | Your discs, newest first, a page at a time: `q` (part of a title), `limit` (default 60), `after` (the previous page's `next_cursor`) |
| GET | `/api/inventory/profile` | The Profile numbers: discs, films, TV shows, hours of film, added this month |
| GET | `/api/inventory/{id}` | One disc, with story, cast and crew from TMDB |
| POST | `/api/inventory` | Add a disc (`tmdb_id` and `media_type` fill the details from TMDB; optional `format`, `condition`, `location`) |
| PATCH | `/api/inventory/{id}` | Update format, location, condition, notes |
| DELETE | `/api/inventory/{id}` | Remove a disc |
| GET | `/api/movies/search?q=` | Search TMDB films and TV shows (each with how many copies you own) |
| GET | `/api/movies/trending` | Films and TV shows trending this week, for Explore |
| GET | `/api/movies/photo-scan` | Whether photo scanning is on, and how many photos you have left today |
| POST | `/api/movies/photo-scan` | Start reading a photo (`photo`, multipart): answers at once with **202** and a job id |
| GET | `/api/movies/photo-scan/jobs/{id}` | A photo scan's status (`queued`, `running`, `done`, `failed`) and, once done, the titles read and matched |
| GET | `/api/movies/{media_type}/{tmdb_id}` | A title's page from TMDB, and how many you own |

## Roadmap

- [x] Accounts: email confirmation, password reset, two-factor, account lock, delete account
- [x] Films and TV shows from TMDB, adding a shelf from one photo, DVD / Blu-ray / 4K formats
- [x] Shelf, title details, profile stats, profile picture and bio
- [x] Cloud deployment (single Docker image)
- [ ] Export your collection (CSV)
- [x] Paging for big shelves (keyset), indexed title search, stats counted in SQL
- [ ] Sort and filter the shelf
- [x] Alembic migrations
- [ ] Frontend tests (Vitest)

## Credits

Film and TV details and covers come from [TMDB](https://www.themoviedb.org/). This product uses
the TMDB API but is not endorsed or certified by TMDB.
