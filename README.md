# NeverDisc

Keep track of your DVD collection. Add films and TV shows by searching or scanning their barcode,
see them on a shelf, click any case for the story and cast, and see stats on what you own.

**Pages:** a home page explaining the app, separate log-in and sign-up pages, and a dashboard with two tabs:
*My collection* (headline stats, search, add, and the shelf) and *Profile* (films vs. shows,
genres, decades, hours of film, and every title you own), and a **Settings** page (from the
account menu) to add a profile picture and bio, change your email or password, and turn on
two-factor authentication.

**Stack:** FastAPI, SQLAlchemy, PostgreSQL, React, TypeScript, Vite, TanStack Query, Docker, GitHub Actions.

## Run it

You need Docker.

```bash
docker compose up --build
```

- App: http://localhost:5173
- API docs (Swagger): http://localhost:8000/docs

### Film and TV search

Searching for films and TV shows (with covers, genres and runtime) needs a free API key from
[TMDB](https://www.themoviedb.org/settings/api). Copy `.env.example` to `.env` in this folder,
paste the key in, and restart:

```
TMDB_API_KEY=your-key
```

Without a key the app still works; you type titles in by hand.

### Barcode scanning

Tap **Scan barcode** on My collection (or in the Add dialog) and point the camera at a disc's
barcode, or type the number in (a USB barcode scanner also works there). The app looks the code
up on [UPCitemdb](https://www.upcitemdb.com/), cleans the product name ("Fury (DVD, 2015)"
becomes "Fury"), picks the most likely title from TMDB (exact title, a year near the one on the
product, TV if the name mentions a season) and opens that title's page: story, cast, and
**Add to my collection**. If it guessed wrong, **Not this one?** lists the other matches. The
barcode is saved with the disc, so scanning it again shows that you already own it.

Each disc also records its **format**: DVD, Blu-ray, or 4K Ultra HD Blu-ray, picked in the
Add dialog's "Your copy" panel (pre-selected when the product name says "Blu-ray" or "4K").
Blu-ray and 4K cases get a coloured band on the shelf, and the profile counts discs per format.

Product names are cached, so each barcode is looked up once. If the lookup service is
unavailable, you type the title instead and the barcode is still saved.

- Browsers only allow the camera on HTTPS pages or on `localhost`. To scan with a phone against
  your dev machine, use the deployed site or an HTTPS tunnel.
- UPCitemdb's free tier needs no key and allows about 100 lookups a day (and a few per minute).
  For more, set `UPCITEMDB_USER_KEY` to a paid key.

### Two-factor authentication

In Settings, **Set up two-factor** shows a QR code for any authenticator app (Google
Authenticator, Microsoft Authenticator, 1Password, Authy...). After you confirm a code, logging
in asks for the 6-digit code after your password. You also get 8 one-time recovery codes for
when the phone is lost. Codes can't be reused, and changing your password signs out every other
device.

### Forgot password (email)

**Forgot password?** on the log-in page emails a link that works once, for 1 hour; using it
signs out every device. Set `APP_URL` (the site's address, used in the link) and `MAIL_FROM`
(the sender, e.g. `NeverDisc <you@gmail.com>`), plus **one** way of sending:

| Variable | When to use it |
| --- | --- |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN` | **Recommended without your own domain.** Sends as your Gmail through Google's API (HTTPS, works on Render's free plan, passes Gmail's checks). Set up below. |
| `BREVO_API_KEY` | Brevo's web API. Free for 300 emails a day, but needs your own domain (Brevo can't send as `@gmail.com`). |
| `RESEND_API_KEY` | Resend's web API; needs your own domain verified in Resend. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | Plain SMTP (e.g. Gmail with an app password). Only where the host allows outgoing mail ports: **Render's free plan blocks them** ("Network is unreachable"). |

Without any of them, development prints the email (with the link) in the backend's log;
production refuses the request until email is set up. If an email doesn't arrive, the server
log says why (look for "Could not send the password reset email").

#### Sending as your Gmail (Gmail API)

1. In [Google Cloud Console](https://console.cloud.google.com/) create a project, open
   **APIs & Services > Library**, find **Gmail API** and click **Enable**.
2. Open **Google Auth Platform** (the OAuth consent screen): **Get started**, app name
   `NeverDisc`, your Gmail as support and contact email, audience **External**.
3. In **Audience**, click **Publish app** (so the token doesn't expire after 7 days).
4. In **Clients**, **Create client**, type **Desktop app**, and copy the Client ID and secret.
5. On your computer: `cd backend` then `.venv\Scripts\python scripts\gmail_token.py`. Paste the
   ID and secret, approve in the browser (on "Google hasn't verified this app" click
   **Advanced > Go to NeverDisc**), and it prints the three `GMAIL_*` values and can send you a
   test email.
6. Put `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN` and
   `MAIL_FROM=NeverDisc <your@gmail.com>` on the server.

The token can only send email. Changing your Google password revokes it; run the script again.

## Run without Docker

Backend (uses a local SQLite file by default):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

## Deploy

The `Dockerfile` in this folder builds one production image that serves both the frontend and
the API, so the whole app runs as a single web service.

1. Create a free PostgreSQL database (for example on [Neon](https://neon.com)) and copy its
   connection string.
2. Create a web service from this repository on a Docker host (for example
   [Render](https://render.com)), using the root `Dockerfile`.
3. Set these environment variables on the service:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | the PostgreSQL connection string |
| `SECRET_KEY` | a long random string |
| `TMDB_API_KEY` | your TMDB key |
| `APP_URL`, `MAIL_FROM`, `BREVO_API_KEY` | for forgot-password emails (see above) |
| `UPCITEMDB_USER_KEY` | optional, a paid UPCitemdb key for more barcode lookups |

The app refuses to start in production without a real `SECRET_KEY`. Health check path:
`/api/health`.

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

## Project layout

```
backend/
  app/
    main.py          app setup, CORS, routers, serves the built frontend
    config.py        settings from environment variables
    database.py      engine and session
    models.py        User, Movie, InventoryItem
    schemas.py       request and response shapes
    security.py      password hashing, JWT
    two_factor.py    authenticator codes (TOTP), QR code, recovery codes
    mailer.py        sending email over SMTP
    deps.py          current-user dependency
    tmdb.py          TMDB API client (films and TV)
    barcodes.py      barcode checks, UPCitemdb lookup, product-name cleaning
    routers/         auth, inventory (with stats), movies (TMDB search, barcode lookup),
                     profile (bio, picture), password_reset
  tests/             pytest, runs on in-memory SQLite
frontend/
  src/
    api.ts           typed API client
    auth.tsx         login state
    router.tsx       tiny history-based router (no dependency)
    pages/           HomePage, LoginPage, SignupPage, ForgotPasswordPage, ResetPasswordPage,
                     SettingsPage, DashboardPage,
                     CollectionTab, ProfileTab
    components/      SiteHeader, AddDvdDialog, BarcodeScanner, DvdCase, TitleDetailsDialog,
                     StatTiles, BarList
```

## API

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/auth/register` | Create an account |
| POST | `/api/auth/login` | Get a JWT (OAuth2 password form, plus `otp` when two-factor is on) |
| GET | `/api/auth/me` | Current user (with `two_factor_enabled`) |
| POST | `/api/auth/forgot-password` | Email a one-time reset link (same answer for any email) |
| POST | `/api/auth/reset-password` | Set a new password with the link's token |
| PATCH | `/api/auth/profile` | Set your bio (up to 300 characters) |
| PUT | `/api/auth/avatar` | Upload a profile picture (JPEG, PNG, WebP or GIF, 2 MB max) |
| DELETE | `/api/auth/avatar` | Remove your profile picture |
| GET | `/api/avatars/{key}` | A profile picture (random, unguessable key; cached) |
| POST | `/api/auth/email` | Change email (needs the password) |
| POST | `/api/auth/password` | Change password; signs out other devices, returns a new token |
| POST | `/api/auth/2fa/setup` | Start two-factor set-up: secret and QR code (needs the password) |
| POST | `/api/auth/2fa/enable` | Confirm with a code; returns the recovery codes once |
| POST | `/api/auth/2fa/disable` | Turn two-factor off (password and a code) |
| GET | `/api/inventory` | Your DVDs, with `q` (title or barcode), `limit`, `offset` |
| GET | `/api/inventory/stats` | Totals (films, TV shows), top genre, oldest and newest |
| GET | `/api/inventory/profile` | Full breakdown: genres, decades, hours of film, every title |
| GET | `/api/inventory/{id}` | One disc, with description, cast and crew from TMDB |
| POST | `/api/inventory` | Add a DVD (send `tmdb_id` and `media_type` to fill details from TMDB, optional `barcode`) |
| PATCH | `/api/inventory/{id}` | Update condition, location, notes |
| DELETE | `/api/inventory/{id}` | Remove a DVD |
| GET | `/api/movies/search?q=` | Search TMDB films and TV shows (needs `TMDB_API_KEY`) |
| GET | `/api/movies/barcode/{code}` | What a barcode is: your shelf first, then UPCitemdb, with the best TMDB match |
| GET | `/api/movies/{media_type}/{tmdb_id}` | A title's page from TMDB (story, cast), and how many you own |

## Roadmap

- [x] Login and personal inventory
- [x] Film search with covers, genres and runtime from TMDB
- [x] TV shows alongside films
- [x] Home screen: shelf of covers, collection summary, empty state
- [x] Barcode scanning from the phone camera
- [ ] Cover photo recognition with a vision model, as a fallback when there is no barcode
- [ ] Alembic migrations
- [ ] Frontend tests (Vitest)
- [x] Cloud deployment (single Docker image)

## Credits

Film and TV details and covers come from [TMDB](https://www.themoviedb.org/). This product uses the TMDB
API but is not endorsed or certified by TMDB.
