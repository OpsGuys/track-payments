# Track Payments

Web system to collect and display electricity invoices (from email) and leasing invoices (from UniCredit e-Leasing portal).

## Run with Docker (recommended)

All apps run as containers. You only need Docker and Docker Compose.

1. Copy `.env.example` to `.env` and set at least `EMAIL_PASSWORD` and optionally `ELEASING_USERNAME` / `ELEASING_PASSWORD` (see Configuration below).

2. Build and start:

```bash
docker compose up -d --build
```

3. Open **http://localhost:8080** for the frontend. The API is at http://localhost:8000; the frontend proxies `/api` to the backend.

- **postgres** — PostgreSQL 18 on port 5432  
- **ollama** — Local LLM for invoice parsing; auto-pulls the model on first start (port 11434)  
- **backend** — FastAPI (migrations run on startup) on port 8000; talks to Ollama at `http://ollama:11434`  
- **frontend** — React SPA served by nginx on port 8080  

The first start takes a few minutes: Ollama downloads the model (~2 GB for llama3.2). Subsequent starts are fast because the model is stored in a Docker volume.

To re-run migrations after a backend image change: `docker compose up -d --build backend`.

## Local development (optional)

Prerequisites: Docker (for PostgreSQL), Python 3.11+, Node.js 18+.

### 1. Start PostgreSQL

```bash
docker compose up -d postgres
```

PostgreSQL 18 runs in Docker; no host install required. The app connects via `DATABASE_URL`.

### 2. Configuration

Copy `.env.example` to `.env` and set:

- **DATABASE_URL** — use `postgresql+asyncpg://trackpay:trackpay@localhost:5432/trackpay` if running Postgres via Docker as above
- **EMAIL_*** — For iCloud (e.g. vutoff@me.com): `EMAIL_HOST=imap.mail.me.com`, `EMAIL_PORT=993`, `EMAIL_USE_SSL=true`, `EMAIL_USER=vutoff@me.com`. Use an **app-specific password** from [appleid.apple.com](https://appleid.apple.com) (not your Apple ID password); the inbox must receive Electrohold emails from `info@invoices.electrohold.bg`
- **ELEASING_USERNAME** / **ELEASING_PASSWORD** — UniCredit e-Leasing portal login
- **FRONTEND_ORIGIN** — `http://localhost:5173` for local dev, or `http://localhost:8080` when using full Docker stack
- **Ollama** — Runs in Docker alongside the other services. To use a different model, set `OLLAMA_MODEL` (e.g. `mistral`, `phi3`). For local dev without Docker, install [Ollama](https://ollama.com), run `ollama pull llama3.2`, and set `OLLAMA_BASE_URL=http://localhost:11434`.

### 3. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -e ".[dev]"
playwright install chromium  # required for leasing scraper
cp ../.env.example .env     # then edit .env with real values
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Frontend

```bash
cd frontend
npm install
cp .env.example .env        # leave VITE_API_URL empty to use dev proxy
npm run dev
```

Open http://localhost:5173. Use the sidebar: **Commodities** (electricity), **Credits** (placeholder), **Leases** (leasing).

### 5. Ingest data

Run ingestion manually (or use the scheduler):

```bash
cd backend
source .venv/bin/activate
python -m app.jobs.fetch_email_invoices
python -m app.jobs.fetch_leasing_invoices
```

**Scheduling:** Run on a schedule via cron or a process scheduler, e.g.:

```bash
# Cron (every day at 6:00)
0 6 * * * cd /path/to/track-payments/backend && .venv/bin/python -m app.jobs.fetch_email_invoices
0 6 * * * cd /path/to/track-payments/backend && .venv/bin/python -m app.jobs.fetch_leasing_invoices
```

Or call the API: `POST /api/jobs/run-email` and `POST /api/jobs/run-leasing` (e.g. from the frontend “Fetch” buttons).

## Project layout

- `backend/` — FastAPI app, DB models, email + leasing ingestion, jobs; includes `Dockerfile`
- `frontend/` — React (Vite) SPA with Commodities / Credits / Leases sections; includes `Dockerfile` and nginx config
- `docker-compose.yml` — Defines **postgres**, **ollama**, **backend**, and **frontend** services; all run as containers
- `ollama-entrypoint.sh` — Starts Ollama server and auto-pulls the configured model
