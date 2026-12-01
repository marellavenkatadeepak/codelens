import re
import secrets
from urllib.parse import quote, urlencode

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session

from .ai_review import enrich_with_ai
from .analyzer import analyze_code, detect_language
from .auth import (
    create_access_token,
    create_oauth_state,
    decode_oauth_state,
    decrypt_secret,
    encrypt_secret,
    get_current_user,
    hash_password,
    verify_password,
)
from .config import settings
from .database import Base, engine, get_db
from .github import exchange_code_for_token, fetch_authenticated_user, fetch_repository_files, fetch_user_repositories
from .models import Review, User
from .pull_request import added_lines, fetch_pull_request, patch_view, post_pull_request_review
from .schemas import AnalyzeRequest, GitHubRepo, GitHubRequest, LoginRequest, PullRequestRequest, Token, UserCreate, UserOut

Base.metadata.create_all(bind=engine)
app = FastAPI(title="CodeLens API", version="1.2.0", description="AI-assisted code review and static analysis API")
allowed_origins = list({origin.rstrip("/") for origin in [settings.frontend_origin, "http://localhost:3000"] if origin})
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

OAUTH_COOKIE = "codelens_oauth_state"
GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_SCOPES = "read:user repo"


@app.get("/health")
def health():
    return {"status": "ok", "service": "codelens-api"}


@app.post("/api/auth/register", response_model=Token)
def register(request: UserCreate, db: Session = Depends(get_db)):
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
    return {"access_token": create_access_token(user.id), "token_type": "bearer", "user": UserOut.model_validate(user)}


@app.post("/api/auth/login", response_model=Token)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == request.email.strip().lower()).first()
    if not user or not user.hashed_password or not verify_password(request.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    return {"access_token": create_access_token(user.id), "token_type": "bearer", "user": UserOut.model_validate(user)}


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
def github_oauth_start(response: Response):
    """Begin GitHub sign-in for a new or existing CodeLens user."""
    url, state = _oauth_response()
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
    if not code or not state or not expected_state or state != expected_state:
        return _oauth_error("GitHub OAuth state mismatch. Please try again.")

    payload = decode_oauth_state(state)
    if not payload:
        return _oauth_error("GitHub OAuth state expired. Please try again.")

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


async def save_review(db: Session, user_id: int, title: str, source: str, source_ref: str, language: str,
                      result: dict, ai_summary: str = "", meta: dict | None = None):
    review = Review(
        user_id=user_id,
        title=title,
        source=source,
        source_ref=source_ref,
        language=language,
        score=result["score"],
        findings=result["findings"],
        meta=meta or {},
        summary=(ai_summary + " " + result["summary"]).strip(),
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return review


@app.post("/api/reviews/analyze")
async def analyze(request: AnalyzeRequest, current_user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    result = analyze_code(request.code, request.language)
    ai_summary = ""
    if request.use_ai:
        ai_summary, result["findings"] = await enrich_with_ai(request.code, request.language, result["findings"])
    weights = {"critical": 25, "high": 15, "medium": 8, "low": 3}
    result["score"] = max(0, 100 - sum(weights.get(f["severity"], 0) for f in result["findings"]))
    review = await save_review(db, current_user.id, request.title, "paste", "", request.language, result, ai_summary)
    return {
        "id": review.id,
        "title": review.title,
        "score": review.score,
        "findings": review.findings,
        "summary": review.summary,
        "counts": result["counts"],
    }


@app.post("/api/reviews/github")
async def analyze_github(request: GitHubRequest, current_user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    user_token = decrypt_secret(current_user.github_access_token) if current_user.github_access_token else None
    try:
        files = await fetch_repository_files(request.repository, access_token=user_token)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read repository: {type(exc).__name__}. Check the name and GitHub permissions.")
    if not files:
        raise HTTPException(status_code=422, detail="No supported source files found in the repository.")

    all_findings, summaries, scores = [], [], []
    for file in files:
        result = analyze_code(file["code"], file["language"])
        ai_summary = ""
        if request.use_ai:
            ai_summary, result["findings"] = await enrich_with_ai(file["code"], file["language"], result["findings"])
        for finding in result["findings"]:
            finding["file"] = file["path"]
            all_findings.append(finding)
        summaries.append(f"{file['path']}: {result['summary']}")
        scores.append(result["score"])
        if ai_summary:
            summaries.append(ai_summary)

    result = {
        "score": round(sum(scores) / len(scores)),
        "findings": all_findings,
        "summary": f"Reviewed {len(files)} source file(s). " + " ".join(summaries[:5]),
    }
    review = await save_review(db, current_user.id, request.repository, "github", request.repository, "mixed", result)
    return {
        "id": review.id,
        "title": review.title,
        "score": review.score,
        "findings": review.findings,
        "summary": review.summary,
        "files_scanned": len(files),
    }


@app.post("/api/reviews/pull-request")
async def analyze_pull_request(request: PullRequestRequest, current_user: User = Depends(get_current_user),
                               db: Session = Depends(get_db)):
    user_token = decrypt_secret(current_user.github_access_token) if current_user.github_access_token else None
    token = user_token or settings.github_token
    if not token:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Connect GitHub to review pull requests.")
    if request.post_comments and not user_token:
        raise HTTPException(status_code=409, detail="Connect GitHub before posting review comments.")

    try:
        pr, files = await fetch_pull_request(request.repository, request.pull_number, token)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read pull request: {type(exc).__name__}. Check the repository, PR number and permissions.")

    all_findings: list[dict] = []
    diff_files: list[dict] = []
    summaries: list[str] = []
    for file in files:
        if not file.get("patch"):
            continue
        language = detect_language(file["path"])
        rendered_patch, line_map = patch_view(file["patch"])
        added = added_lines(file["patch"])
        if not added:
            continue
        synthetic_code = "\n".join(source for _, _, source in added)
        result = analyze_code(synthetic_code, language)
        ai_summary = ""
        if request.use_ai:
            ai_summary, result["findings"] = await enrich_with_ai(synthetic_code, language, result["findings"])
        file_findings = []
        for finding in result["findings"]:
            index = finding["line"] - 1
            if not 0 <= index < len(added):
                continue
            position, new_line, _ = added[index]
            finding.update({
                "id": f"{file['path']}:{new_line}:{finding['id']}",
                "file": file["path"],
                "line": new_line,
                "position": position,
            })
            file_findings.append(finding)
            all_findings.append(finding)
        diff_files.append({
            "path": file["path"],
            "language": language,
            "status": file["status"],
            "additions": file["additions"],
            "deletions": file["deletions"],
            "patch": rendered_patch,
            "line_map": {str(k): v for k, v in line_map.items()},
            "findings": file_findings,
        })
        summaries.append(f"{file['path']}: {result['summary']}")
        if ai_summary and "disabled" not in ai_summary.lower():
            summaries.append(ai_summary)

    weights = {"critical": 25, "high": 15, "medium": 8, "low": 3}
    score = max(0, 100 - sum(weights.get(f["severity"], 0) for f in all_findings))
    meta = {"pull_request": pr, "diff_files": diff_files}
    result = {
        "score": score,
        "findings": all_findings,
        "summary": f"Reviewed {len(diff_files)} changed file(s) in PR #{pr['number']}. " + " ".join(summaries[:4]),
    }
    review = await save_review(db, current_user.id, f"{request.repository}#{pr['number']}",
                               "pull_request", pr["url"], "mixed", result, meta=meta)

    posted = {"posted": 0}
    if request.post_comments:
        comments = [
            {
                "path": f["file"],
                "line": f["line"],
                "body": f"**{f['title']}** (`{f['severity']}`)\n\n{f['description']}\n\n**Recommendation:** {f['recommendation']}",
            }
            for f in all_findings
            if f.get("line")
        ]
        try:
            posted = await post_pull_request_review(
                request.repository, pr["number"], user_token, pr["head_sha"],
                f"CodeLens found {len(comments)} potential issue(s) in the added lines.", comments,
            )
        except Exception as exc:
            posted = {"posted": 0, "error": type(exc).__name__}

    return {
        "id": review.id,
        "title": review.title,
        "score": review.score,
        "findings": review.findings,
        "summary": review.summary,
        "pull_request": pr,
        "diff_files": diff_files,
        "posted_comments": posted,
    }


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
    payload = {
        "id": review.id,
        "title": review.title,
        "source": review.source,
        "score": review.score,
        "findings": review.findings,
        "summary": review.summary,
        "created_at": review.created_at,
    }
    if review.source == "pull_request" and review.meta:
        payload.update(review.meta)
    return payload
