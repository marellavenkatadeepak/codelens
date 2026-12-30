import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

from alembic import command
from alembic.config import Config
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import desc
from sqlalchemy.orm import Session

from .auth import (
    create_access_token,
    decrypt_secret,
    get_current_user,
    hash_password,
    verify_password,
)
from .config import settings
from .database import Base, engine, get_db
from .github import fetch_user_repositories
from . import auth, jobs, ratelimit, review_service
from .models import Review, User
from . import passkeys, social, change_review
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
    exempt_paths={"/api/auth/login", "/api/auth/register"},
)
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(SecurityHeadersMiddleware)
ratelimit.configure(engine)


def auth_rate_limit(request: Request) -> None:
    ratelimit.enforce_auth(request)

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


@app.post("/api/auth/logout")
def logout(response: Response):
    auth.clear_auth_cookies(response)
    return {"ok": True}


@app.get("/api/auth/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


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


app.include_router(change_review.router)
social.install(app, get_db, get_current_user, auth_rate_limit)
passkeys.install(app, get_db, get_current_user, auth_rate_limit)
