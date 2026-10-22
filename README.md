# TrailVista

Book Himalayan treks online: browse routes, pick a departure date, and pay securely with Razorpay.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<!-- TODO: add a CI build badge once a workflow exists. Version is not published; frontend/package.json is 0.1.0. -->

## Overview

TrailVista is a full-stack booking site for a trekking and expedition company. Trekkers can discover treks, sign in with email or Google, and pay for a fixed departure. The React frontend talks to Supabase for auth and to a FastAPI backend that creates Razorpay orders, verifies payments, records bookings, and emails receipts. Prices live on the server, so the client can't change what gets charged.

## Demo

- Live site: <https://trailvista.vercel.app>
- API docs (Swagger): <https://trailvista.onrender.com/docs>

| Home | Trek detail | Booking |
| :---: | :---: | :---: |
| ![Home page](docs/screenshots/home.png) | ![Trek detail page](docs/screenshots/trek-detail.png) | ![Booking checkout](docs/screenshots/booking.png) |

<!-- TODO: add a short GIF of the booking flow -->

## Features

- **Trek discovery:** search and filter by difficulty, season, duration, and region. Destination, category, and expedition pages are included.
- **Departure dates:** fixed departures with slot indicators.
- **Auth:** email and password signup with verification, Google sign-in, and password recovery (Supabase Auth with PKCE).
- **Payments:** Razorpay checkout in INR. The server verifies the HMAC-SHA256 signature, and a Razorpay webhook acts as a backup.
- **Bookings:** each paid booking is saved to Supabase Postgres, and an account page shows upcoming and past bookings and payments.
- **Email receipts:** HTML booking confirmations are sent through Resend, or through SMTP when Resend isn't configured.
- **Enquiries:** contact and per-trek enquiry forms are rate limited to 5 per client every 15 minutes and 200 globally per hour.
- **Keep-alive cron:** a daily Vercel Cron job pings Supabase so a free-tier project doesn't pause.
- **Content pages:** blog, gallery, reviews, FAQ, safety, and the legal pages. Light and dark themes.

## Getting Started

### Prerequisites

| Tool | Version | Notes |
| :--- | :--- | :--- |
| Node.js | 24.x | Pinned in `frontend/package.json` `engines` |
| npm | Ships with Node | |
| Python | 3.11+ | Render runs 3.11.12 |
| Supabase project | — | For auth and Postgres |
| Razorpay account | — | Test mode keys work locally |

### Installation

```bash
git clone https://github.com/thedevkansal/trailvista.git
cd trailvista
```

Backend (macOS/Linux):

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Backend (Windows PowerShell):

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Frontend (in a second terminal, from the repo root):

```bash
cd frontend
npm install
```

Database: open the Supabase SQL editor and run every file in `supabase/migrations/` in numeric order (`001_` through `008_`).

### Configuration

Create `backend/.env` for the backend and `frontend/.env.local` for the frontend. Both are git-ignored.

> [!CAUTION]
> `SUPABASE_SERVICE_ROLE_KEY` bypasses Row Level Security. Keep it in `backend/.env` only. Never put it in the frontend.

**Backend (`backend/.env`)**

| Name | Description | Example |
| :--- | :--- | :--- |
| `SUPABASE_URL` | Supabase project URL | `https://<PROJECT_REF>.supabase.co` |
| `SUPABASE_ANON_KEY` | Public anon key, used to validate user JWTs | `<SUPABASE_ANON_KEY>` |
| `SUPABASE_SERVICE_ROLE_KEY` | Service role key for writing bookings and enquiries | `<SUPABASE_SERVICE_ROLE_KEY>` |
| `RAZORPAY_KEY_ID` | Razorpay key ID | `rzp_test_<KEY_ID>` |
| `RAZORPAY_KEY_SECRET` | Razorpay key secret, used to sign and verify orders | `<RAZORPAY_KEY_SECRET>` |
| `RAZORPAY_WEBHOOK_SECRET` | Secret set on the `/api/payments/webhook` webhook in Razorpay | `<RAZORPAY_WEBHOOK_SECRET>` |
| `CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:3000` |
| `RESEND_API_KEY` | Optional. When set, email goes through Resend instead of SMTP | `re_<RESEND_API_KEY>` |
| `EMAIL_FROM` | Verified sender for Resend | `bookings@<YOUR_DOMAIN>` |
| `SMTP_HOST` | SMTP host, used when Resend isn't set | `smtp.gmail.com` |
| `SMTP_PORT` | SMTP port | `587` |
| `SMTP_USER` | SMTP username | `<SMTP_USER>` |
| `SMTP_PASS` | SMTP password or app password | `<SMTP_PASS>` |
| `SMTP_FROM_EMAIL` | Sender address for SMTP | `bookings@<YOUR_DOMAIN>` |
| `SMTP_FROM_NAME` | Sender display name | `TrailVista Expeditions` |
| `SMTP_SUPPORT_EMAIL` | Support email shown in receipts | `support@<YOUR_DOMAIN>` |
| `SMTP_SUPPORT_PHONE` | Support phone shown in receipts | `+91 <PHONE>` |
| `TRAILVISTA_SITE_URL` | Site link shown in receipts | `https://trailvista.vercel.app` |
| `ENQUIRY_NOTIFY_EMAIL` | Optional. Inbox that receives enquiry notifications | `team@<YOUR_DOMAIN>` |

`CORS_ORIGINS` defaults to `http://localhost:3000,http://localhost:5173` if you leave it unset.

**Frontend (`frontend/.env.local`)**

| Name | Description | Example |
| :--- | :--- | :--- |
| `REACT_APP_SUPABASE_URL` | Supabase project URL | `https://<PROJECT_REF>.supabase.co` |
| `REACT_APP_SUPABASE_ANON_KEY` | Supabase anon key | `<SUPABASE_ANON_KEY>` |
| `REACT_APP_BACKEND_URL` | Backend base URL | `http://localhost:8000` |
| `REACT_APP_RAZORPAY_KEY_ID` | Razorpay key ID. Checkout is disabled without it | `rzp_test_<KEY_ID>` |
| `REACT_APP_RAZORPAY_CONFIG_ID` | Optional. Razorpay checkout config ID | `config_<ID>` |

**Vercel only (keep-alive cron)**

| Name | Description | Example |
| :--- | :--- | :--- |
| `CRON_SECRET` | Optional. Restricts `/api/keep-alive` to Vercel Cron calls | `<RANDOM_STRING>` |

**Supabase dashboard**

- Under Authentication → URL Configuration, add `http://localhost:3000/auth/callback` and your production `/auth/callback` URL as redirect URLs.
- For Google sign-in, create a Google OAuth web client whose redirect URI is `https://<PROJECT_REF>.supabase.co/auth/v1/callback`. Then add its client ID and secret under Authentication → Sign In / Providers → Google.

## Usage

Start the backend from `backend/` with the venv active:

```bash
python -m uvicorn server:app --reload --port 8000
```

Start the frontend from `frontend/`:

```bash
npm start
```

The app opens at <http://localhost:3000>. Interactive API docs are at <http://localhost:8000/docs>.

Health check:

```bash
curl http://localhost:8000/health
```

```json
{"status":"ok"}
```

Submit an enquiry (this writes a row to Supabase):

```bash
curl -X POST http://localhost:8000/api/enquiries -H "Content-Type: application/json" -d '{"source":"contact","name":"Test User","email":"test@example.com","phone":"+91 9000000000","subject":"general"}'
```

```json
{"success":true}
```

Build the frontend for production:

```bash
npm run build
```

### API endpoints

| Method | Path | Auth | Purpose |
| :--- | :--- | :---: | :--- |
| `GET` | `/health` | No | Liveness check |
| `POST` | `/api/payments/create-order` | Supabase JWT | Create a Razorpay order for `trek_id`, priced on the server |
| `POST` | `/api/payments/verify` | Supabase JWT | Verify the signature, save the booking, and send the receipt |
| `POST` | `/api/payments/webhook` | Razorpay signature | Backup path for recording a payment |
| `POST` | `/api/enquiries` | No (rate limited) | Contact or trek enquiry |

## Project Structure

```text
trailvista/
├── backend/                 FastAPI app
│   ├── server.py            App entry: CORS, /health, router wiring
│   ├── payments.py          Razorpay order, verify, and webhook routes
│   ├── enquiries.py         Enquiry route and in-memory rate limiter
│   ├── email_service.py     Receipt templates; sends via Resend or SMTP
│   └── trek_prices.py       Server-side trek prices (INR)
├── frontend/                React SPA (Create React App + Tailwind)
│   ├── src/pages/           Route pages (Home, TrekDetail, Account, ...)
│   ├── src/components/      Shared UI (Navbar, TrekCard, AuthLayout, ...)
│   ├── src/context/         Auth and theme providers
│   ├── src/data/            Trek and blog content
│   ├── src/lib/             Supabase client, payment and enquiry services
│   ├── api/keep-alive.js    Vercel serverless function for the cron job
│   └── vercel.json          Cron schedule and security headers
├── supabase/migrations/     SQL schema, RLS, grants, RPCs (run in order)
├── tests/                   Backend pytest suite (payments, enquiries)
├── docs/screenshots/        README images
└── render.yaml              Render blueprint for the backend
```

## Tech Stack

- **Frontend:** React 19, React Router 7, Tailwind CSS 3, Framer Motion, lucide-react, Create React App
- **Backend:** Python 3.11, FastAPI, Uvicorn, Pydantic 2, Razorpay Python SDK
- **Data and auth:** Supabase (Postgres, Auth, RLS)
- **Email:** Resend or SMTP
- **Hosting:** Vercel (frontend and cron), Render (backend)

## Roadmap / Known Issues

**Known issues**

- Trek prices are defined twice: in `backend/trek_prices.py` and in `frontend/src/data/treksData.js`. Update both together. The backend copy decides what gets charged.
- The enquiry rate limit lives in process memory. It resets when the backend restarts and isn't shared across instances.
- `REACT_APP_RAZORPAY_CONFIG_ID` falls back to a hardcoded config ID in `frontend/src/lib/paymentService.js`.

**Roadmap**

- [ ] Admin dashboard for bookings and departures
- [ ] Live seat inventory management
- [ ] Coupon codes
- [ ] PDF invoices attached to receipts

<!-- TODO: confirm roadmap items are still current -->

## Contributing

1. Fork the repo, then create a branch from `main`:

   ```bash
   git checkout -b feat/<SHORT_NAME>
   ```

2. Set up the backend and frontend as described in [Getting Started](#getting-started).
3. Install the backend test dependencies from the repo root:

   ```bash
   pip install -r backend/requirements.txt -r backend/requirements-dev.txt
   ```

4. Run the backend tests from the repo root. They mock Razorpay and Supabase, so no `.env` is needed:

   ```bash
   pytest tests/
   ```

5. Run the frontend tests from `frontend/`:

   ```bash
   npm test -- --watchAll=false
   ```

6. Use [Conventional Commits](https://www.conventionalcommits.org) (`feat:`, `fix:`, `chore:`, ...) and keep each commit focused.
7. Push your branch and open a pull request against `main`. Describe what changed and how you tested it.

If you add a migration, number it after the latest file in `supabase/migrations/`.

## License

[MIT](LICENSE) © 2026 Dev Kansal

## Acknowledgements / Contact

- Built on [Supabase](https://supabase.com), [Razorpay](https://razorpay.com), [FastAPI](https://fastapi.tiangolo.com), and [Create React App](https://create-react-app.dev).
- Partner and company logos in `frontend/public/logos/` belong to their owners.
- Questions or bugs: [open an issue](https://github.com/thedevkansal/trailvista/issues).

<!-- TODO: add maintainer contact (email or social) if you want one public -->
