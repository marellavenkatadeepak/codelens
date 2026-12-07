import logging
import os
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode

from alembic import command
from alembic.config import Config
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from .auth import (
    create_access_token,
    create_oauth_state,
    decode_access_token,
    decode_oauth_state,
    decrypt_secret,
    encrypt_secret,
    get_current_user,
    hash_password,
    verify_password,
)
from .config import settings
from .database import Base, engine, get_db
from .github import exchange_code_for_token, fetch_authenticated_user, fetch_user_repositories
from . import auth, jobs, ratelimit, review_service
from .models import Review, User
from .security import CsrfMiddleware, SecurityHeadersMiddleware
from .schemas import AnalyzeRequest, GitHubRepo, GitHubRequest, LoginRequest, PullRequestRequest, Token, UserCreate, UserOut

Base.metadata.create_all(bind=engine)
logger = logging.getLogger(__name__)


def _run_migrations() -> None:
    """Bring existing databases up to date on startup (idempotent)."""
    if os.getenv("CODELENS_SKIP_MIGRATIONS") == "1":
        return
    backend_dir = Path(__file__).resolve().parent.parent
    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "migrations"))
    command.upgrade(config, "head")
    logger.info("Database migrations are up to date")


@asynccontextmanager
async def lifespan(_: FastAPI):
    _run_migrations()
    jobs.start_worker()
    try:
        yield
    finally:
        jobs.stop_worker()


class VercelRewritePathMiddleware:
    """Restore the original path that Vercel places in a rewrite query parameter."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            pairs = parse_qsl(scope.get("query_string", b"").decode("latin-1"), keep_blank_values=True)
            original = None
            kept = []
            for key, value in pairs:
                if key == "__vercel_path":
                    original = value
                else:
                    kept.append((key, value))
            if original is not None:
                scope = dict(scope)
                scope["path"] = "/" + original.lstrip("/")
                scope["raw_path"] = scope["path"].encode("utf-8")
                scope["query_string"] = urlencode(kept).encode("latin-1")
        await self.app(scope, receive, send)


app = FastAPI(title="CodeLens API", version="1.3.0", description="AI-assisted code review and static analysis API",
              lifespan=lifespan)
app.add_middleware(VercelRewritePathMiddleware)
allowed_origins = list({origin.rstrip("/") for origin in [settings.frontend_origin, "http://localhost:3000"] if origin})
app.add_middleware(
    CsrfMiddleware,
    auth_cookie=auth.ACCESS_COOKIE,
    csrf_cookie=auth.CSRF_COOKIE,
    allowed_origins=set(allowed_origins),
    exempt_paths={"/api/auth/login", "/api/auth/register", "/api/auth/session"},
)
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(SecurityHeadersMiddleware)
ratelimit.configure(engine)


def auth_rate_limit(request: Request) -> None:
    ratelimit.enforce_auth(request)

OAUTH_COOKIE = "codelens_oauth_state"
GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_SCOPES = "read:user repo"


@app.get("/health")
def health():
    return {"status": "ok", "service": "codelens-api"}


@app.post("/api/auth/register", response_model=Token, dependencies=[Depends(auth_rate_limit)])
def register(request: UserCreate, response: Response, db: Session = Depends(get_db)):
    email = request.email.strip().lower()
    username = request.username.strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username is already taken")
    user = User(email=email, username=username, hashed_password=hash_password(request.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id)
    auth.set_auth_cookies(response, token)
    return {"access_token": token, "token_type": "bearer", "user": UserOut.model_validate(user)}


@app.post("/api/auth/login", response_model=Token, dependencies=[Depends(auth_rate_limit)])
def login(request: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == request.email.strip().lower()).first()
    if not user or not user.hashed_password or not verify_password(request.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    token = create_access_token(user.id)
    auth.set_auth_cookies(response, token)
    return {"access_token": token, "token_type": "bearer", "user": UserOut.model_validate(user)}


class SessionRequest(BaseModel):
    access_token: str


@app.post("/api/auth/session", response_model=UserOut)
def exchange_session(request: SessionRequest, response: Response, db: Session = Depends(get_db)):
    """Exchange a GitHub sign-in token for an httpOnly session cookie."""
    subject = decode_access_token(request.access_token)
    if not subject or not subject.isdigit():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session token")
    user = db.get(User, int(subject))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session token")
    auth.set_auth_cookies(response, request.access_token)
    return UserOut.model_validate(user)


@app.post("/api/auth/logout")
def logout(response: Response):
    auth.clear_auth_cookies(response)
    return {"ok": True}


@app.get("/api/auth/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


def _oauth_response(user_id: int | None = None) -> tuple[str, str]:
    state = create_oauth_state(user_id)
    query = urlencode({
        "client_id": settings.github_client_id,
        "redirect_uri": settings.github_oauth_redirect_uri,
        "scope": GITHUB_SCOPES,
        "state": state,
    })
    return f"{GITHUB_AUTHORIZE_URL}?{query}", state


def _set_oauth_cookie(response: Response, state: str) -> None:
    response.set_cookie(
        OAUTH_COOKIE,
        state,
        max_age=600,
        httponly=True,
        samesite="lax",
        secure=settings.frontend_origin.startswith("https://"),
        path="/",
    )


@app.get("/api/auth/github/start")
def github_oauth_start(response: Response, redirect: bool = False):
    """Begin GitHub sign-in for a new or existing CodeLens user.

    With ``redirect=1`` the endpoint answers with a 302 so the browser can open
    it as a top-level navigation; the OAuth state cookie is then first-party on
    the API origin and is returned by GitHub on the callback.
    """
    url, state = _oauth_response()
    if redirect:
        target = RedirectResponse(url)
        _set_oauth_cookie(target, state)
        return target
    _set_oauth_cookie(response, state)
    return {"url": url}


@app.get("/api/auth/github/link")
def github_oauth_link(response: Response, current_user: User = Depends(get_current_user)):
    """Connect GitHub to the currently signed-in CodeLens account."""
    url, state = _oauth_response(current_user.id)
    _set_oauth_cookie(response, state)
    return {"url": url}


def _oauth_error(message: str, *, delete_cookie: bool = True) -> RedirectResponse:
    target = f"{settings.frontend_origin.rstrip('/')}/auth/github#error={quote(message)}"
    response = RedirectResponse(target)
    if delete_cookie:
        response.delete_cookie(OAUTH_COOKIE, path="/")
    return response


def _unique_username(db: Session, login: str, email: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_.-]", "-", login or email.split("@")[0] or "github-user")[:45]
    username = base
    suffix = 1
    while db.query(User).filter(User.username == username).first():
        username = f"{base[:40]}-{suffix}"
        suffix += 1
    return username


@app.get("/api/auth/github/callback")
async def github_oauth_callback(request: Request, code: str | None = None, state: str | None = None,
                                error: str | None = None, db: Session = Depends(get_db)):
    expected_state = request.cookies.get(OAUTH_COOKIE)
    if error:
        return _oauth_error(f"GitHub authorization cancelled: {error}")
    if not code or not state:
        return _oauth_error("GitHub OAuth state mismatch. Please try again.")

    payload = decode_oauth_state(state)
    if not payload:
        return _oauth_error("GitHub OAuth state expired. Please try again.")

    # Sign-in requires the state cookie. Linking is bound to an account by the
    # signed state, so it can complete from the API domain without the cookie.
    if expected_state:
        if state != expected_state:
            return _oauth_error("GitHub OAuth state mismatch. Please try again.")
    elif not payload.get("uid"):
        return _oauth_error("GitHub OAuth state mismatch. Please try again.")

    try:
        access_token = await exchange_code_for_token(code)
        profile = await fetch_authenticated_user(access_token)
    except Exception as exc:
        return _oauth_error(f"GitHub sign-in failed: {type(exc).__name__}")

    github_id = str(profile.get("id", ""))
    if not github_id:
        return _oauth_error("GitHub did not return a user id.")
    github_login = profile.get("login") or f"github-{github_id}"
    email = (profile.get("email") or f"{github_login}@users.noreply.github.com").strip().lower()
    by_github_id = db.query(User).filter(User.github_id == github_id).first()

    user: User | None
    linked_user_id = payload.get("uid")
    if linked_user_id:
        user = db.get(User, int(linked_user_id))
        if not user:
            return _oauth_error("The signed-in account no longer exists.")
        if by_github_id and by_github_id.id != user.id:
            return _oauth_error("That GitHub account is already linked to another user.")
    else:
        user = by_github_id or db.query(User).filter(User.email == email).first()
        if not user:
            user = User(
                email=email,
                username=_unique_username(db, github_login, email),
                hashed_password=hash_password(secrets.token_urlsafe(32)),
            )
            db.add(user)
        elif user.github_id and user.github_id != github_id:
            return _oauth_error("An account with this email is linked to a different GitHub identity.")

    user.github_id = github_id
    user.github_login = github_login
    user.github_access_token = encrypt_secret(access_token)
    db.add(user)
    db.commit()
    db.refresh(user)

    target = f"{settings.frontend_origin.rstrip('/')}/auth/github#token={quote(create_access_token(user.id))}"
    response = RedirectResponse(target)
    response.delete_cookie(OAUTH_COOKIE, path="/")
    return response


@app.get("/api/github/repos", response_model=list[GitHubRepo])
async def github_repositories(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not current_user.github_access_token:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Connect your GitHub account first.")
    try:
        token = decrypt_secret(current_user.github_access_token)
        return await fetch_user_repositories(token)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not list GitHub repositories: {type(exc).__name__}")


@app.post("/api/reviews/analyze")
async def analyze(request: AnalyzeRequest, current_user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    return await review_service.analyze_paste(db, current_user.id, request)


@app.post("/api/reviews/github")
async def analyze_github(request: GitHubRequest, current_user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    return await review_service.scan_github(db, current_user.id, request.repository, request.use_ai)


@app.post("/api/reviews/pull-request")
async def analyze_pull_request(request: PullRequestRequest, current_user: User = Depends(get_current_user),
                               db: Session = Depends(get_db)):
    return await review_service.review_pull_request(
        db, current_user.id, request.repository, request.pull_number,
        request.use_ai, request.post_comments,
    )


@app.post("/api/jobs/github", status_code=status.HTTP_202_ACCEPTED)
def queue_github_job(request: GitHubRequest, background_tasks: BackgroundTasks,
                     current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = jobs.enqueue_job(db, current_user.id, "github_scan",
                           {"repository": request.repository, "use_ai": request.use_ai})
    if os.getenv("CODELENS_DISABLE_WORKER") != "1":
        background_tasks.add_task(jobs.process_one)
    return jobs.job_to_dict(job)


@app.post("/api/jobs/pull-request", status_code=status.HTTP_202_ACCEPTED)
def queue_pull_request_job(request: PullRequestRequest, background_tasks: BackgroundTasks,
                           current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = jobs.enqueue_job(db, current_user.id, "pull_request", {
        "repository": request.repository,
        "pull_number": request.pull_number,
        "use_ai": request.use_ai,
        "post_comments": request.post_comments,
    })
    if os.getenv("CODELENS_DISABLE_WORKER") != "1":
        background_tasks.add_task(jobs.process_one)
    return jobs.job_to_dict(job)


@app.get("/api/jobs")
def list_jobs(limit: int = 20, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (db.query(jobs.Job)
            .filter(jobs.Job.user_id == current_user.id)
            .order_by(desc(jobs.Job.created_at))
            .limit(min(max(limit, 1), 100))
            .all())
    return [jobs.job_to_dict(row) for row in rows]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(jobs.Job).filter(jobs.Job.id == job_id, jobs.Job.user_id == current_user.id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return jobs.job_to_dict(job)


@app.get("/api/reviews")
def list_reviews(limit: int = 20, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(Review)
        .filter(Review.user_id == current_user.id)
        .order_by(desc(Review.created_at))
        .limit(min(max(limit, 1), 100))
        .all()
    )


@app.get("/api/reviews/{review_id}")
def get_review(review_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    review = db.query(Review).filter(Review.id == review_id, Review.user_id == current_user.id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    return review_service.review_payload(review)
