# CodeLens — AI-Assisted Code Review Platform

[![CI](https://github.com/marellavenkatadeepak/codelens/actions/workflows/ci.yml/badge.svg)](https://github.com/marellavenkatadeepak/codelens/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=next.js&logoColor=white)](https://nextjs.org/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

CodeLens is a full-stack code-review platform that combines **deterministic static analysis** with **optional Gemini-powered review**. It analyzes pasted source code, scans public or connected GitHub repositories, reviews pull-request diffs, assigns a heuristic quality score, explains every finding, and stores private, per-user review history.

> **Safety note:** CodeLens never executes submitted code. Static-analysis rules are heuristics, not a guarantee that code is safe or bug-free. AI findings can be incorrect — verify every recommendation before acting on it.

**Live demo:** [codelens-rosy.vercel.app](https://codelens-rosy.vercel.app)  
**API health:** [codelens-api-chi.vercel.app/health](https://codelens-api-chi.vercel.app/health)  
**Database:** Neon PostgreSQL (`aws-ap-southeast-1`)

---

## How to read the code

Start with the [analyzer](backend/app/analyzer.py) for deterministic checks, then follow [review scoring and storage](backend/app/review_service.py). The [analyzer tests](backend/tests/test_analyzer.py) exercise rules without requiring an AI provider.

After backend setup, run `python -m pytest -q tests/test_analyzer.py` from `backend/`. A clean result only covers the rules implemented for that language. Review each finding before changing code.

```mermaid
flowchart LR
    UI[Next.js] --> API[FastAPI]
    API --> Rules[Static checks]
    API -. Optional .-> AI[Gemini]
    Rules --> Review[Review findings]
    AI --> Review
```

Individual project by Marella Venkata Deepak. Automated dependency updates are tracked separately.

## Screenshots

![CodeLens workbench showing a completed review with score, severity counts and inline findings](docs/screenshots/codelens-workbench.jpg)

---

## Table of Contents

- [Screenshots](#screenshots)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Architecture](#architecture)
- [Repository Layout](#repository-layout)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [Database & Migrations](#database--migrations)
- [GitHub OAuth](#github-oauth)
- [Background Jobs](#background-jobs)
- [API Reference](#api-reference)
- [Testing](#testing)
- [CI/CD & Dependency Automation](#cicd--dependency-automation)
- [Deployment](#deployment)
- [Security & Limitations](#security--limitations)
- [Work Log](#work-log)
- [License](#license)

---

## Features

### Review capabilities

- **Paste-and-review:** submit a snippet, choose a language, and get findings with severity, location and remediation guidance.
- **Repository scanning:** connect GitHub with OAuth and pick a repository from a live picker; scan up to 12 supported source files from the default branch.
- **Pull-request review:** analyze only the added lines of a PR diff, annotate them, and optionally post findings back as GitHub review comments.
- **Durable background jobs:** queue large repository or PR scans, poll job status, and render the result automatically when complete.
- **Explainable scoring:** every review returns a 0–100 quality score, severity counts and human-readable findings.

### Detection rules

| Category | Examples |
|---|---|
| Secrets | Hardcoded API keys, tokens, passwords, exposed private keys |
| Injection | `eval` / `exec`, SQL string interpolation, unsafe deserialization |
| Python | Shell calls (`os.system`, `subprocess` with `shell=True`), disabled TLS verification, long functions, syntax errors |
| JavaScript / TypeScript | HTML injection, dynamic function construction, tokens in web storage |
| Java | Process execution, concatenated SQL |
| Go | Command execution, weak hashes, insecure TLS |
| Ruby | Unsafe YAML loading, interpolated shell commands |
| Hygiene | Debug output, `TODO` / `FIXME` markers |

### Platform

- Optional **Gemini enrichment** — deterministic analysis works with no API key.
- **Accounts & auth:** bcrypt password hashing, httpOnly cookie sessions with CSRF protection, private per-user history. Bearer tokens remain supported for API clients.
- **GitHub sign-in or account linking**, with the GitHub access token encrypted at rest (Fernet, derived from `JWT_SECRET`); the browser never receives it.
- **Severity filters**, quality score and saved review history in the dashboard.
- **FastAPI + SQLAlchemy** backend, **Next.js + TypeScript** frontend with a hand-written CSS design system.
- **Docker Compose** PostgreSQL stack for local parity with production.

---

## Tech Stack

### Backend

| Package | Version | Role |
|---|---|---|
| `fastapi` | 0.165.0 | REST API framework |
| `uvicorn[standard]` | 0.55.0 | ASGI server |
| `sqlalchemy` | 2.0.40 | ORM and persistence |
| `psycopg[binary]` | 3.3.9 | PostgreSQL driver (psycopg 3) |
| `alembic` | 1.14.0 | Schema migrations |
| `pydantic-settings` | 2.16.3 | Typed configuration |
| `httpx` | 0.29.0 | Outbound GitHub / Gemini calls |
| `PyJWT` | 2.15.1 | Access tokens and OAuth state |
| `bcrypt` | 4.2.1 | Password hashing |
| `cryptography` | 44.0.0 | Fernet token encryption |
| `pytest` | 8.3.5 | Test runner |

Runtime: **Python 3.12** on Vercel (`.python-version`), Python 3.11+ locally.

### Frontend

| Package | Version | Role |
|---|---|---|
| `next` | 16.4.6 | React framework (App Router, Turbopack) |
| `react` / `react-dom` | 19.x | UI runtime |
| `typescript` | 7.0.2 | Type checking |
| `lucide-react` | 1.84.0 | Icons |
| CSS | native | Design tokens and component styles in `app/globals.css` |

Runtime: **Node.js 20.9+** (Next.js 16 minimum), npm 10+.

Interface: built on the Cobalt theme from Together AI's Hallmark skill (cool near-white paper, Familjen Grotesk and IBM Plex Sans, graphite code surfaces, cut-corner panels and keycap controls, one electric cobalt signal), with layout patterns referenced from the Kombai Gallery dashboard and form collections.

### Infrastructure

- **Vercel** — two projects: `codelens` (Next.js) and `codelens-api` (Python serverless).
- **Neon PostgreSQL** — managed database.
- **GitHub Actions** — CI (tests, migrations, frontend build).
- **Dependabot** — weekly pip, npm and GitHub Actions updates.

---

## Architecture

```text
Browser (Next.js 16 + React 19 + TypeScript)
                    │
                    │ HTTPS / JSON + JWT
                    ▼
            FastAPI REST API
      ┌─────────┬──────────┬──────────┬───────────┐
   Auth/JWT  Analyzer   Gemini   GitHub OAuth  Jobs
                    │
                    ▼
             SQLAlchemy ORM
                    │
                    ▼
      SQLite (local) / PostgreSQL (Docker, Neon)
```

- The API is stateless apart from the database, so it runs on Vercel Functions, Render or any container platform.
- The analyzer is pure Python and has no network dependency; GitHub and Gemini are optional integrations.
- The frontend reads its API origin from `NEXT_PUBLIC_API_URL` at build time.

---

## Repository Layout

```text
backend/
  api/index.py          Vercel Python serverless entrypoint
  app/
    main.py             FastAPI app, routes, CORS, Vercel path middleware
    auth.py             Registration, login, JWT, GitHub OAuth
    analyzer.py         Deterministic static-analysis rules
    ai_review.py        Optional Gemini enrichment
    github.py           GitHub REST client (repos, files, PRs)
    pull_request.py     PR diff parsing and comment posting
    jobs.py             Durable background job queue + worker
    review_service.py   Review orchestration and persistence
    models.py           SQLAlchemy models
    schemas.py          Pydantic request/response models
    database.py         Engine and session management
    config.py           Settings
  migrations/versions/  Alembic revisions 0001–0003
  tests/                Pytest suite (25 tests)
  requirements.txt
  vercel.json           Serverless function + rewrite config
  Dockerfile
frontend/
  app/                  Next.js App Router pages
  components/           Dashboard, auth panel, GitHub icon
  lib/                  API client and auth helpers
  package.json
.github/
  workflows/ci.yml      Backend tests + migrations + frontend build
  dependabot.yml
docker-compose.yml      API + PostgreSQL 16
vercel.json             Legacy multi-service descriptor
```

---

## Prerequisites

| Requirement | Version |
|---|---|
| Python | 3.11+ (3.12 recommended) |
| Node.js | 20.9+ |
| npm | 10+ |
| PostgreSQL | Optional — SQLite is the local default |
| Docker Desktop | Optional — for the Compose stack |
| Gemini API key | Optional — enables AI enrichment |
| GitHub OAuth app | Optional — enables GitHub sign-in and repo scans |

---

## Quick Start

### 1. Backend (SQLite)

```bash
cd backend
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env        # Windows
# cp .env.example .env        # macOS / Linux

uvicorn app.main:app --reload --port 8000
```

- API: <http://localhost:8000>
- Interactive docs: <http://localhost:8000/docs>
- Health: <http://localhost:8000/health>

The schema is created automatically on startup, and pending Alembic migrations are applied.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000>.

Point the dashboard at a different API by creating `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

### 3. Create an account

The dashboard requires sign-in. Register with email/password or click **Continue with GitHub**. Passwords are bcrypt-hashed and the API issues an httpOnly, SameSite=Lax session cookie plus a CSRF token cookie; the dashboard sends the token in `X-CSRF-Token` for state-changing requests. Review history is filtered by `user_id`, so accounts cannot read each other's reviews.

### 4. Optional AI review

Add a Gemini key to `backend/.env` and restart:

```env
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.0-flash
```

Without a key, deterministic analysis remains fully available.

### 5. Docker Compose (PostgreSQL)

```bash
docker compose up --build
```

This starts PostgreSQL 16 and the API on port `8000`. Run the frontend separately:

```bash
cd frontend
npm install
npm run dev
```

---

## Configuration

### Backend (`backend/.env`)

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | Production | `sqlite:///./codelens.db` | SQLAlchemy connection string |
| `JWT_SECRET` | Production | `dev-only-change-me` | Signs JWTs and derives the Fernet key |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `10080` | Access-token lifetime (7 days) |
| `FRONTEND_ORIGIN` | Production | `http://localhost:3000` | Allowed CORS origin |
| `GEMINI_API_KEY` | No | — | Enables Gemini enrichment |
| `GEMINI_MODEL` | No | `gemini-2.0-flash` | Gemini model id |
| `GITHUB_TOKEN` | No | — | Server-wide token for unauthenticated public repo scans |
| `GITHUB_CLIENT_ID` | No | — | GitHub OAuth app client id |
| `GITHUB_CLIENT_SECRET` | No | — | GitHub OAuth app secret |
| `GITHUB_OAUTH_REDIRECT_URI` | No | `http://localhost:8000/api/auth/github/callback` | OAuth callback |
| `CODELENS_DISABLE_WORKER` | Serverless | — | Set `1` to disable the in-process job poller |
| `CODELENS_SKIP_MIGRATIONS` | No | — | Set `1` only for controlled test databases |
| `RATE_LIMIT_AUTH` | No | `60` | Auth requests per IP per window (`0` disables) |
| `RATE_LIMIT_WINDOW_SECONDS` | No | `60` | Rate-limit window |

Generate a production secret:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Frontend (`frontend/.env.local` or Vercel env)

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_API_URL` | Public backend origin, no trailing slash |

Never commit `.env` files or API keys. Only `.env.example` is tracked.

---

## Database & Migrations

Local development defaults to SQLite. Production uses Neon PostgreSQL.

```bash
cd backend
alembic upgrade head
```

| Revision | Purpose |
|---|---|
| `0001_add_auth` | Users, password hashes, GitHub identity |
| `0002_add_review_meta` | Review ownership and pull-request metadata |
| `0003_add_jobs` | Durable background job table |

Migrations are applied automatically on API startup. Set `CODELENS_SKIP_MIGRATIONS=1` only when an external process owns the schema.

---

## GitHub OAuth

Create an OAuth App under **GitHub → Settings → Developer settings → OAuth Apps → New OAuth App**:

- **Application name:** `CodeLens`
- **Homepage URL:** `http://localhost:3000` (and the deployed dashboard URL)
- **Authorization callback URL:** `http://localhost:8000/api/auth/github/callback` (and `https://<dashboard-domain>/api/auth/github/callback`)

Then set the client credentials on the API service and point the redirect at the dashboard origin:

```env
GITHUB_CLIENT_ID=...
GITHUB_CLIENT_SECRET=...
GITHUB_OAUTH_REDIRECT_URI=https://<dashboard-domain>/api/auth/github/callback
```

For local development the redirect stays `http://localhost:8000/api/auth/github/callback`.

The flow uses a short-lived, JWT-signed `state` cookie for CSRF protection. Sign-in opens `/api/auth/github/start?redirect=1` on the dashboard origin as a top-level navigation, so the state cookie is first-party there and returned when GitHub redirects to the proxied `/api/auth/github/callback`. The callback redirects to the dashboard with a one-time token in the fragment; the dashboard removes it from the address bar and exchanges it at `/api/auth/session` for an httpOnly session cookie. The returned GitHub access token is encrypted at rest with Fernet and never sent to the browser. You can sign in with GitHub from the login screen or link GitHub to an existing account from the dashboard.

---

## Background Jobs

Tick **Run in background** before scanning a repository or pull request. The API stores the job in the `jobs` table and returns `202`; an in-process worker claims queued jobs, runs the review and stores the result. The dashboard polls `/api/jobs/{id}` and renders the review when it completes.

- On Vercel serverless, set `CODELENS_DISABLE_WORKER=1` — long-lived pollers are not appropriate there.
- For multi-instance production, replace the poller with Celery/RQ + Redis; the job table and endpoints stay the same.

---

## API Reference

Browser requests authenticate with the httpOnly session cookie and send `X-CSRF-Token` on unsafe methods. API clients may instead send `Authorization: Bearer <token>`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/api/auth/register` | Create account; sets session and CSRF cookies |
| `POST` | `/api/auth/login` | Log in; sets session and CSRF cookies |
| `POST` | `/api/auth/logout` | Clear the session cookies |
| `POST` | `/api/auth/session` | Exchange a GitHub sign-in token for a session cookie |
| `GET` | `/api/auth/me` | Current user |
| `GET` | `/api/auth/github/start` | Begin GitHub sign-in (add `?redirect=1` for a 302) |
| `GET` | `/api/auth/github/link` | Link GitHub to the signed-in user |
| `GET` | `/api/auth/github/callback` | OAuth callback; redirects to the dashboard with a one-time token |
| `GET` | `/api/github/repos` | Repositories visible to the connected account |
| `POST` | `/api/reviews/analyze` | Analyze pasted code |
| `POST` | `/api/reviews/github` | Scan a GitHub repository |
| `POST` | `/api/reviews/pull-request` | Review PR added lines; optionally post comments |
| `POST` | `/api/jobs/github` | Queue a repository scan (`202`) |
| `POST` | `/api/jobs/pull-request` | Queue a pull-request review (`202`) |
| `GET` | `/api/jobs` | List the current user's jobs |
| `GET` | `/api/jobs/{id}` | Poll one job's status and result |
| `GET` | `/api/reviews` | List the current user's reviews |
| `GET` | `/api/reviews/{id}` | Retrieve one of the current user's reviews |

### Example

```bash
curl -X POST http://localhost:8000/api/reviews/analyze \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{"code":"print(\"hello\")","language":"python","title":"Example","use_ai":false}'
```

---

## Testing

```bash
cd backend
pip install -r requirements.txt
pytest -q
```

The suite covers the analyzer rules, authentication and ownership, GitHub PR mapping, and the background job lifecycle.

Current status: **25 passed**.

Frontend verification:

```bash
cd frontend
npm run build
```

---

## CI/CD & Dependency Automation

`.github/workflows/ci.yml` runs on every push and pull request to `main`:

1. **Backend** — install dependencies, apply Alembic migrations against SQLite, run `pytest -q`.
2. **Frontend** — `npm ci`, then a production `next build` (which includes TypeScript checking).

Dependabot checks **pip**, **npm** and **GitHub Actions** weekly, with a limit of five open PRs per ecosystem.

---

## Deployment

### Verified Vercel + Neon deployment

The live demo runs as **two Vercel projects** backed by Neon PostgreSQL:

| Component | URL |
|---|---|
| Frontend (`codelens`) | https://codelens-rosy.vercel.app |
| Backend (`codelens-api`) | https://codelens-api-chi.vercel.app |
| Health | https://codelens-api-chi.vercel.app/health |
| Database | Neon project `codelens` (`aws-ap-southeast-1`) |

The backend is a **Vercel Python 3.12 serverless function** (`backend/api/index.py`, `backend/vercel.json`). It restores the original path that Vercel places in a rewrite query parameter, so FastAPI routes work unchanged. The frontend is a Next.js app that reads its API base from `NEXT_PUBLIC_API_URL`.

### Backend environment variables (`codelens-api`)

| Variable | Required | Value |
|---|---|---|
| `DATABASE_URL` | Yes | Neon pooled PostgreSQL URL |
| `JWT_SECRET` | Yes | Long random secret |
| `FRONTEND_ORIGIN` | Yes | `https://codelens-rosy.vercel.app` |
| `CODELENS_DISABLE_WORKER` | Yes | `1` |
| `GEMINI_API_KEY` | Optional | Enables AI enrichment |
| `GITHUB_TOKEN` | Optional | Public repo scans without login |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | Optional | GitHub sign-in |
| `GITHUB_OAUTH_REDIRECT_URI` | Optional | `https://<dashboard-domain>/api/auth/github/callback` |

### Frontend environment variable (`codelens`)

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_API_URL` | `https://codelens-api-chi.vercel.app` |

### Verification performed

Health, registration, login, a deterministic paste review, authenticated review history, `401` on unauthenticated access, and the browser flow (sign-in → run review → findings and score). The database schema is created and migrated on startup.

> The root `vercel.json` describes a multi-service setup, but Vercel deploys this project with `frontend` as its Root Directory. The verified production path is the two-project layout above.

### Alternative: Render + Vercel

<details>
<summary>Legacy single-service instructions</summary>

**Backend — Render**

1. Create a Web Service from the repository.
2. Root directory: `backend`.
3. Build: `pip install -r requirements.txt`.
4. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
5. Create managed PostgreSQL and set `DATABASE_URL` (use `postgresql://` if Render gives `postgres://`).
6. Set `FRONTEND_ORIGIN`, `JWT_SECRET`, and optional Gemini/GitHub variables. Run `alembic upgrade head` once.

**Frontend — Vercel**

1. Import the repository, set root directory to `frontend`.
2. Add `NEXT_PUBLIC_API_URL` with the Render API base (no trailing slash).
3. Deploy, then set the backend `FRONTEND_ORIGIN` to the Vercel domain.

</details>

Additional guides: [`VERCEL_SETUP.md`](VERCEL_SETUP.md), [`DEPLOYMENT_FIXES.md`](DEPLOYMENT_FIXES.md), [`SECURE_SETUP.md`](SECURE_SETUP.md), [`NEON_QUICKSTART.md`](NEON_QUICKSTART.md).

---

## Security & Limitations

Full threat model, implemented controls and hardening roadmap: [`SECURITY.md`](SECURITY.md).

- **No code execution.** Submitted code is parsed and pattern-matched only.
- **Heuristic analysis.** Findings are indicators, not proof; false positives and false negatives are expected.
- **AI can be wrong.** Gemini output is advisory and must be verified.
- **Secrets.** GitHub tokens are encrypted at rest; `.env` files are git-ignored.
- **Auth.** The dashboard uses httpOnly, SameSite=Lax session cookies with double-submit CSRF protection and same-origin API proxying; bearer tokens remain available for API clients. There is no server-side session revocation beyond expiry.
- **Rate limiting.** Registration and login are limited per IP using shared counters in the `rate_limit_counters` table, so every instance enforces one budget. If the database is unreachable the limiter falls back to per-instance counting.
- **Worker.** The in-process poller is single-instance; use a real queue for horizontal scaling.

Before a commercial launch, add per-user limits for review endpoints, request/response size limits, structured observability, a privacy/retention policy, and dependency review.

---

## Work Log

| Milestone | Summary |
|---|---|
| Core analyzer | Deterministic multi-language rules, severity model, quality score |
| Accounts | bcrypt auth, JWT, per-user review privacy |
| GitHub integration | OAuth sign-in/linking, repo picker, file scanning, PR diff review and inline comments |
| Background jobs | Durable job table, worker, `202` queueing and polling |
| AI enrichment | Optional Gemini review with graceful no-key fallback |
| Deployment | Vercel Python 3.12 API + Next.js frontend + Neon PostgreSQL, verified end-to-end |
| CI/CD | GitHub Actions tests/migrations/build, Dependabot for pip/npm/actions |
| Dependency modernization | FastAPI 0.165, uvicorn 0.55, Next.js 16, React 19, TypeScript 7, lucide-react 1.84; all tests and production builds green |
| Tooling fixes | Replaced removed lucide brand icon with an inline GitHub mark; updated tsconfig for TypeScript 7 (`ES2017`); refreshed Next 16 generated types |
| Security hardening | Added API/frontend security headers, per-IP auth rate limiting and a threat-model doc; removed demo accounts from production |
| Distributed rate limiting | Moved auth limit counters into a shared `rate_limit_counters` table so all serverless instances enforce one budget, with an in-process fallback |
| Cookie sessions | Moved dashboard auth from `localStorage` to httpOnly, SameSite=Lax cookies proxied same-origin, with double-submit CSRF headers, origin checks and a GitHub token-to-session exchange |
| Interface redesign | Rebuilt auth and workbench in the Cobalt documentation system: near-white paper, Familjen Grotesk and IBM Plex Sans, graphite editor and diff surfaces, cut-corner panels, keycap buttons, and one electric cobalt signal; removed the unused Tailwind pipeline |
| GitHub sign-in live | Configured the production OAuth app with the dashboard-origin callback, set the API client credentials, styled the callback screen, and verified GitHub sign-in plus linked repository listing end-to-end |
| Final QA | Re-ran the 25-test suite, confirmed the CI build is green, verified live health and security headers, added a regression test for the no-key AI fallback, and reworded that fallback so the public UI no longer points at backend files |
| Social previews | Added Open Graph and Twitter card metadata with the workbench screenshot so shared demo links render a real preview; verified live |

---

## Portfolio Description

**CodeLens — AI-Assisted Code Review Platform** · Next.js, TypeScript, FastAPI, Python, PostgreSQL, Gemini API

- Built a full-stack review platform that scans pasted code and GitHub repositories for security, correctness and maintainability issues using explainable static-analysis rules and optional LLM-assisted review.
- Designed REST APIs and persistent review history with FastAPI and SQLAlchemy; implemented severity-based findings, remediation guidance and heuristic quality scoring.
- Integrated GitHub OAuth, repository scanning, pull-request diff review with inline comments, and durable background jobs.
- Deployed a serverless Python API and Next.js dashboard on Vercel with Neon PostgreSQL, backed by CI and automated dependency updates.

---

## Related Projects

Part of a three-project portfolio:

- [Sentinel](https://sentinel-green-tau.vercel.app) — explainable phishing and URL threat triage.
- [CloudPulse](https://cloudpulse-inky.vercel.app) — synthetic uptime, latency and incident monitoring.

---

## License

MIT — see [LICENSE](LICENSE).
