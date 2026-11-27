# CodeLens — AI-assisted code review

CodeLens is a full-stack portfolio project that combines deterministic static analysis with optional Gemini-powered review. It can analyze pasted source code, inspect a public GitHub repository, assign a heuristic quality score, explain findings, and save review history.

> **Important:** CodeLens does not execute submitted code. Static-analysis rules are heuristics, not a guarantee that code is safe or bug-free. AI findings can be incorrect; verify every recommendation.

## Features

- Paste code and select a language for a review.
- Scan up to 12 supported source files from a public GitHub repository's default branch.
- Detect common hardcoded secrets, unsafe `eval`/`exec`, SQL string interpolation, broad Python exception handlers, debug prints, TODO/FIXME comments, long Python functions and Python syntax errors.
- Optional Gemini enrichment; deterministic analysis works without an AI key.
- Severity filters, code-quality score and saved review history.
- FastAPI backend, Next.js/TypeScript frontend, SQLAlchemy persistence and Docker Compose PostgreSQL setup.

## Architecture

```text
Browser (Next.js + TypeScript + Tailwind)
                |
                | HTTP / JSON
                v
        FastAPI REST API
          /          \
         v            v
 Static analyzer   Optional Gemini API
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

### 4. Optional GitHub token

Public repositories work without authentication, subject to GitHub's unauthenticated API rate limits. Set `GITHUB_TOKEN` in `backend/.env` to increase the rate limit. Only use a token with the minimum required permissions; this MVP's public-repository scan does not need private-repository access.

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

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/api/reviews/analyze` | Analyze pasted code |
| POST | `/api/reviews/github` | Scan a GitHub repository |
| GET | `/api/reviews` | List recent reviews |
| GET | `/api/reviews/{id}` | Retrieve a review |

Example request:

```bash
curl -X POST http://localhost:8000/api/reviews/analyze \
  -H "Content-Type: application/json" \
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
   - `GEMINI_API_KEY` (Optional) — Enable AI code review
   - `GITHUB_TOKEN` (Optional) — Analyze private repositories

3. **Vercel auto-deploys** using the included `vercel.json` configuration

**Verification:**
After deployment, test these endpoints:
- `https://your-project.vercel.app/` — Frontend
- `https://your-project.vercel.app/api/health` — Backend health check
- `https://your-project.vercel.app/api/reviews` — API endpoint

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
7. Set `FRONTEND_ORIGIN` to the deployed Vercel URL, plus optional `GEMINI_API_KEY` and `GITHUB_TOKEN`.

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
