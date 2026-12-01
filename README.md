# CodeLens — AI-assisted code review

CodeLens is a full-stack portfolio project that combines deterministic static analysis with optional Gemini-powered review. It can analyze pasted source code, inspect a public GitHub repository, assign a heuristic quality score, explain findings, and save review history.

> **Important:** CodeLens does not execute submitted code. Static-analysis rules are heuristics, not a guarantee that code is safe or bug-free. AI findings can be incorrect; verify every recommendation.

## Features

- Paste code and select a language for a review.
- Connect GitHub with OAuth and choose a repository from a picker instead of typing `owner/repo`.
- Scan up to 12 supported source files from a connected repository's default branch.
- Review a pull request's added lines with inline annotations and optionally post findings as GitHub review comments.
- Queue large repository/PR scans as durable background jobs and follow their status in the dashboard.
- Detect common hardcoded secrets, exposed private keys, unsafe `eval`/`exec`, SQL string interpolation, debug output and TODO/FIXME comments.
- Apply language-specific security rules for Python (shell calls, unsafe deserialization, disabled TLS verification), JavaScript/TypeScript (HTML injection, dynamic functions, tokens in web storage), Java (process execution, concatenated SQL), Go (commands, weak hashes, insecure TLS) and Ruby (unsafe YAML, interpolated shell commands).
- Flag long Python functions and Python syntax errors.
- Optional Gemini enrichment; deterministic analysis works without an AI key.
- Severity filters, code-quality score and saved review history.
- User accounts with bcrypt password hashing and JWT bearer tokens.
- Private, per-user review history; users cannot read each other's reviews.
- GitHub sign-in or account linking with an encrypted, per-user access token.
- FastAPI backend, Next.js/TypeScript frontend, SQLAlchemy persistence and Docker Compose PostgreSQL setup.

## Architecture

```text
Browser (Next.js + TypeScript + Tailwind)
                |
                | HTTP / JSON
                v
        FastAPI REST API
     /      |       |       \
Auth/JWT  Analyzer  Gemini  GitHub OAuth
                    |
                    v
 SQLAlchemy ORM
         |
         v
 SQLite (local) / PostgreSQL (Docker or hosted)
```

## Run locally (quickest: SQLite)

Requirements: Python 3.11+, Node.js 18+, npm.

### 1. Start the API

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env  # Windows; macOS/Linux: cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

The API is at `http://localhost:8000`; interactive API docs are at `http://localhost:8000/docs`.

### 2. Start the frontend (new terminal)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

The frontend defaults to `http://localhost:8000`. To change it, create `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

### 3. Enable optional AI review

Add a Gemini API key to `backend/.env`:

```env
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.0-flash
```

Restart the API. Without a key, deterministic analysis remains available. Do not commit `.env` or expose API keys in frontend variables.

### 4. Create an account

The dashboard requires sign-in. Create an account with email/password or click **Continue with GitHub**. Passwords are hashed with bcrypt; the API issues a JWT bearer token stored in the browser. Review history is filtered by `user_id`, so one account cannot read another account's reviews.

Set `JWT_SECRET` in `backend/.env` before deploying. Generate one with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 5. Connect GitHub with OAuth

Create a GitHub OAuth App at **Settings → Developer settings → OAuth Apps → New OAuth App**:

- **Application name:** `CodeLens`
- **Homepage URL:** `http://localhost:3000`
- **Authorization callback URL:** `http://localhost:8000/api/auth/github/callback`

For the deployed demo, add a second callback URL: `https://<your-backend-domain>/api/auth/github/callback`.

Add the credentials to `backend/.env`:

```env
GITHUB_CLIENT_ID=your_client_id
GITHUB_CLIENT_SECRET=your_client_secret
GITHUB_OAUTH_REDIRECT_URI=http://localhost:8000/api/auth/github/callback
```

The OAuth flow uses a short-lived, JWT-signed `state` cookie to prevent CSRF. The returned GitHub access token is encrypted at rest with a Fernet key derived from `JWT_SECRET`, and the frontend never receives it. `GITHUB_TOKEN` remains optional as a server-wide fallback for unauthenticated public-repository scans.

You can either sign in with GitHub from the login screen or click **Connect GitHub** from the dashboard to link GitHub to an existing email/password account.

### Background jobs

Tick **Run in background** before reviewing a repository or pull request. The API stores the job in the `jobs` table and returns `202`; an in-process worker claims queued jobs, runs the review and stores the result. The dashboard polls `/api/jobs/{id}` and renders the completed review automatically.

Set `CODELENS_DISABLE_WORKER=1` when running the API in environments where a long-lived worker is inappropriate (for example, serverless). For a multi-instance production deployment, replace the built-in poller with Celery/RQ and Redis; the job table and endpoints stay the same.

### Database migrations

The initial schema is created automatically, but existing databases need the auth columns. From `backend/`:

```bash
alembic upgrade head
```

Migrations `0001_add_auth`, `0002_add_review_meta` and `0003_add_jobs` add accounts, review ownership, pull-request metadata and the background job table. The API also applies pending migrations on startup, so deployments pick up schema changes automatically. Set `CODELENS_SKIP_MIGRATIONS=1` only in controlled test environments that manage their own schema.

## Run with Docker Compose (PostgreSQL API)

From the repository root:

```bash
docker compose up --build
```

Then run the frontend separately:

```bash
cd frontend
npm install
npm run dev
```

For AI in Compose, export `GEMINI_API_KEY` before running `docker compose up` or add it to a root `.env` file. The compose stack starts PostgreSQL and the API.

## Tests

```bash
cd backend
pip install -r requirements.txt
pytest -q
```

GitHub Actions runs the backend test suite, applies Alembic migrations and builds the Next.js app on every push and pull request to `main`. Dependabot opens weekly dependency update PRs for pip, npm and GitHub Actions.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/api/auth/register` | Create account and receive JWT |
| POST | `/api/auth/login` | Log in and receive JWT |
| GET | `/api/auth/me` | Current user |
| GET | `/api/auth/github/start` | Begin GitHub sign-in (returns authorize URL) |
| GET | `/api/auth/github/link` | Link GitHub to the signed-in user |
| GET | `/api/auth/github/callback` | OAuth callback; redirects to the frontend with a JWT fragment |
| GET | `/api/github/repos` | List repositories visible to the connected account |
| POST | `/api/reviews/analyze` | Analyze pasted code |
| POST | `/api/reviews/github` | Scan a GitHub repository |
| POST | `/api/reviews/pull-request` | Review PR added lines; optionally post inline comments |
| POST | `/api/jobs/github` | Queue a repository scan (returns `202`) |
| POST | `/api/jobs/pull-request` | Queue a pull-request review (returns `202`) |
| GET | `/api/jobs` | List the current user's jobs |
| GET | `/api/jobs/{id}` | Poll one job's status and result |
| GET | `/api/reviews` | List the current user's reviews |
| GET | `/api/reviews/{id}` | Retrieve one of the current user's reviews |

All `/api/reviews/*` endpoints require `Authorization: Bearer <token>`.

Example request:

```bash
curl -X POST http://localhost:8000/api/reviews/analyze \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{"code":"print(\"hello\")", "language":"python", "title":"Example", "use_ai":false}'
```

## Deployment

### Vercel Multi-Service Deployment (Recommended)

This project is configured for Vercel's multi-service deployment, allowing both backend and frontend to be deployed together as a single project.

**Prerequisites:**
- Vercel account connected to your GitHub repository
- PostgreSQL database (Vercel Postgres, Supabase, Neon, or similar)

**Quick Deploy:**

1. **Push to GitHub:**
   ```bash
   git push origin main
   ```

2. **Configure environment variables in Vercel:**
   - `DATABASE_URL` (Required) — PostgreSQL connection string
   - `JWT_SECRET` (Required) — Long random secret for signing access tokens
   - `GEMINI_API_KEY` (Optional) — Enable AI code review
   - `GITHUB_TOKEN` (Optional) — Analyze private repositories
   - `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` (Optional) — GitHub sign-in
   - `GITHUB_OAUTH_REDIRECT_URI` (Optional) — Set to `https://<your-backend-domain>/api/auth/github/callback`

3. **Vercel auto-deploys** using the included `vercel.json` configuration

**Verification:**
After deployment, test these endpoints:
- `https://your-project.vercel.app/` — Frontend
- `https://your-project.vercel.app/api/health` — Backend health check
- `https://your-project.vercel.app/api/reviews` — authenticated reviews endpoint (requires Bearer token)

Run the included verification script:
```powershell
.\verify-deployment.ps1
```

**📖 Detailed Setup Guide:** See [`VERCEL_SETUP.md`](VERCEL_SETUP.md) for complete deployment instructions, database setup, troubleshooting, and monitoring.

**🔧 Deployment Fixes:** See [`DEPLOYMENT_FIXES.md`](DEPLOYMENT_FIXES.md) for technical details about the Vercel configuration.

### Alternative: Separate Services (Render + Vercel)

<details>
<summary>Click to expand legacy deployment instructions</summary>

#### Backend — Render

1. Push this repository to GitHub.
2. Create a new **Web Service** on Render and select the repository.
3. Set the root directory to `backend`.
4. Use build command: `pip install -r requirements.txt`.
5. Use start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
6. Create a managed PostgreSQL database and set `DATABASE_URL` to its **internal** connection URL. Render's URL may begin with `postgres://`; if needed use `postgresql://`.
7. Set `FRONTEND_ORIGIN` to the deployed Vercel URL, `JWT_SECRET` to a long random value, plus optional `GEMINI_API_KEY` and `GITHUB_TOKEN`. Run `alembic upgrade head` once against the database before serving traffic.

#### Frontend — Vercel

1. Import the GitHub repository into Vercel.
2. Set the project root directory to `frontend`.
3. Add `NEXT_PUBLIC_API_URL` with the deployed Render API base URL (no trailing slash).
4. Deploy. Update the backend's `FRONTEND_ORIGIN` to the Vercel domain and redeploy/restart the backend.

</details>

### Production hardening before real users

This is a portfolio MVP, not a hardened commercial service. Before public launch, add authentication and per-user authorization, request rate limiting, file/response size controls, background jobs for large repositories, stricter GitHub URL validation, secret redaction, audit logging, database migrations (Alembic), structured observability, and a clear privacy/retention policy. Consider pinning and reviewing dependency versions regularly.

## Suggested GitHub repository description

`AI-assisted code review platform combining explainable static analysis, optional Gemini insights, GitHub repository scanning and a full-stack review dashboard.`

## Resume bullet (use only after you have run and verified it)

**CodeLens — AI-Assisted Code Review Platform** | Next.js, TypeScript, FastAPI, Python, PostgreSQL, Gemini API
- Built a full-stack code review platform that scans pasted code and GitHub repositories for security, correctness and maintainability issues using deterministic static-analysis rules and optional LLM-assisted review.
- Designed REST APIs and persistent review history with FastAPI and SQLAlchemy; implemented severity-based findings, actionable recommendations and heuristic code-quality scoring.
