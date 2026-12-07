# CodeLens security model

CodeLens is a portfolio project, but it accepts untrusted source code and stores GitHub access tokens. This document records the controls that are implemented and the risks that remain.

## Threat model

The primary abuse cases are:

1. **Malicious source code** — a submitted snippet or repository file tries to exploit the analyzer or the server.
2. **Cross-tenant access** — one account reads another account's reviews, jobs or GitHub connection.
3. **GitHub token theft** — an attacker obtains a stored OAuth access token.
4. **OAuth CSRF** — a forged callback links an attacker's GitHub account to a victim.
5. **Resource exhaustion** — very large files, many files or repeated scans.
6. **Secret exposure** — the JWT signing key, GitHub client secret or Gemini key leaks.
7. **Misleading AI output** — a prompt-injected repository comment manipulates the review.

## Implemented controls

### Code is never executed

The analyzer is pure Python pattern matching. Submitted code is decoded and scanned as text; it is never imported, evaluated or run in a subprocess. There is no `eval`, `exec` or shell call on user content.

### Input limits

- Paste reviews are capped at 100 KB.
- Repository scans read at most 12 supported source files from the default branch.
- GitHub API calls use timeouts and bounded responses.
- Request bodies are validated by Pydantic models.

### Authentication and authorization

- Passwords hashed with bcrypt.
- JWTs signed with `JWT_SECRET`.
- The dashboard stores the session JWT in an `HttpOnly`, `SameSite=Lax` cookie. A companion non-`HttpOnly` CSRF cookie is echoed in `X-CSRF-Token` on state-changing requests.
- `Authorization: Bearer <token>` remains supported for API clients and tests; bearer requests are exempt from CSRF checks because browsers never attach that header automatically.
- Every review and job query is scoped to the authenticated `user_id`.
- Users cannot read, list or delete another user's reviews or jobs.
- GitHub access tokens are encrypted at rest with Fernet, using a key derived from `JWT_SECRET`, and are never returned to the browser.

### Session and CSRF enforcement

- `POST /api/auth/register`, `/api/auth/login` and `/api/auth/logout` set or clear the session and CSRF cookies.
- The browser talks to the API through a same-origin rewrite/proxy, so the cookie is first-party and `SameSite=Lax` blocks cross-site sends.
- `CsrfMiddleware` rejects state-changing cookie-authenticated requests that omit or mismatch `X-CSRF-Token`, and rejects unsafe requests carrying an unexpected `Origin`.
- Login and registration are exempt from the token check because no authenticated session exists yet.

### OAuth

- The OAuth `state` is a short-lived JWT stored in an httpOnly, SameSite=Lax cookie.
- Sign-in starts with a top-level navigation to the API's `/api/auth/github/start?redirect=1`, so the state cookie is first-party when GitHub calls back.
- The callback verifies the state before exchanging the code and redirects to the dashboard with a one-time sign-in token in the URL fragment. The dashboard immediately posts that token to `/api/auth/session`, which validates it and replaces it with an httpOnly session cookie; the token is removed from the address bar first.
- Linking is bound to the signed state's user id, so it can complete from the API origin without relying on a cross-site state cookie.
- The frontend receives only the CodeLens session, never the GitHub token.

### Rate limiting

`app/ratelimit.py` limits registration and login per client IP (default 60 requests per 60 seconds, configurable with `RATE_LIMIT_AUTH` and `RATE_LIMIT_WINDOW_SECONDS`). Counters are stored in the shared `rate_limit_counters` table, so every serverless instance pointing at the same database enforces a single budget. If the database is unreachable, the limiter falls back to per-instance counting instead of failing requests.

### Secrets and exposure

- `.env` files are git-ignored; only `.env.example` is tracked.
- Production values live in the Vercel project environment, not the repository.
- CORS is restricted to the configured dashboard origin.
- API responses include `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy` and, over HTTPS, HSTS.

### AI enrichment

Gemini is optional and disabled when no key is configured. Model output is treated as untrusted advisory text and rendered as plain data. Repository content cannot cause code execution.

## Residual risks

- **Cookie sessions and CSRF:** the session cookie is httpOnly and SameSite=Lax, and state-changing requests require a matching double-submit token. A cross-site attacker cannot read the CSRF cookie or set the custom header. A compromised same-origin script could still act as the user, and there is no server-side session revocation besides expiry.
- **Rate limiting is best-effort:** registration and login use shared database counters across instances, but a database outage degrades enforcement to per-instance counting and review endpoints are not limited.
- **In-process worker:** the background job poller is single-instance and is disabled on serverless. A multi-instance deployment needs a real queue.
- **Heuristic and AI accuracy:** findings can be false positives or false negatives. AI output can be wrong.
- **GitHub scope:** the OAuth app requests `repo` and `read:user`, which is broader than strictly necessary for public repositories.
- **Dependency supply chain:** dependencies are pinned, but no SBOM or provenance verification is published.

## Reporting

This is a personal portfolio project. If you find a vulnerability, open a private security advisory on the GitHub repository rather than a public issue.
