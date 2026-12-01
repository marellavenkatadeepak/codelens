"""Review orchestration shared by synchronous endpoints and background workers."""
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from .ai_review import enrich_with_ai
from .analyzer import analyze_code, detect_language
from .auth import decrypt_secret
from .config import settings
from .github import fetch_repository_files
from .models import Review, User
from .pull_request import added_lines, fetch_pull_request, patch_view, post_pull_request_review
from .schemas import AnalyzeRequest

WEIGHTS = {"critical": 25, "high": 15, "medium": 8, "low": 3}


def score_findings(findings: list[dict]) -> int:
    return max(0, 100 - sum(WEIGHTS.get(f["severity"], 0) for f in findings))


def save_review(db: Session, user_id: int, title: str, source: str, source_ref: str, language: str,
                result: dict, ai_summary: str = "", meta: dict | None = None) -> Review:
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


def review_payload(review: Review) -> dict:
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


def _user_token(db: Session, user_id: int) -> str | None:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Account no longer exists")
    return decrypt_secret(user.github_access_token) if user.github_access_token else None


async def analyze_paste(db: Session, user_id: int, request: AnalyzeRequest) -> dict:
    result = analyze_code(request.code, request.language)
    ai_summary = ""
    if request.use_ai:
        ai_summary, result["findings"] = await enrich_with_ai(request.code, request.language, result["findings"])
    result["score"] = score_findings(result["findings"])
    review = save_review(db, user_id, request.title, "paste", "", request.language, result, ai_summary)
    return {
        "id": review.id,
        "title": review.title,
        "score": review.score,
        "findings": review.findings,
        "summary": review.summary,
        "counts": result["counts"],
    }


async def scan_github(db: Session, user_id: int, repository: str, use_ai: bool = True) -> dict:
    token = _user_token(db, user_id)
    try:
        files = await fetch_repository_files(repository, access_token=token)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Could not read repository: {type(exc).__name__}. Check the name and GitHub permissions.",
        )
    if not files:
        raise HTTPException(status_code=422, detail="No supported source files found in the repository.")

    all_findings, summaries, scores = [], [], []
    for file in files:
        result = analyze_code(file["code"], file["language"])
        ai_summary = ""
        if use_ai:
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
    review = save_review(db, user_id, repository, "github", repository, "mixed", result)
    return {
        "id": review.id,
        "title": review.title,
        "score": review.score,
        "findings": review.findings,
        "summary": review.summary,
        "files_scanned": len(files),
    }


async def review_pull_request(db: Session, user_id: int, repository: str, pull_number: int,
                              use_ai: bool = True, post_comments: bool = False) -> dict:
    user_token = _user_token(db, user_id)
    token = user_token or settings.github_token
    if not token:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Connect GitHub to review pull requests.")
    if post_comments and not user_token:
        raise HTTPException(status_code=409, detail="Connect GitHub before posting review comments.")

    try:
        pr, files = await fetch_pull_request(repository, pull_number, token)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Could not read pull request: {type(exc).__name__}. Check the repository, PR number and permissions.",
        )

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
        if use_ai:
            ai_summary, result["findings"] = await enrich_with_ai(synthetic_code, language, result["findings"])
        file_findings = []
        for finding in result["findings"]:
            index = finding["line"] - 1
            if not 0 <= index < len(added):
                continue
            _, new_line, _ = added[index]
            finding.update({
                "id": f"{file['path']}:{new_line}:{finding['id']}",
                "file": file["path"],
                "line": new_line,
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

    result = {
        "score": score_findings(all_findings),
        "findings": all_findings,
        "summary": f"Reviewed {len(diff_files)} changed file(s) in PR #{pr['number']}. "
                   + " ".join(summaries[:4]),
    }
    meta = {"pull_request": pr, "diff_files": diff_files}
    review = save_review(db, user_id, f"{repository}#{pr['number']}",
                         "pull_request", pr["url"], "mixed", result, meta=meta)

    posted = {"posted": 0}
    if post_comments:
        grouped: dict[tuple[str, int], list[dict]] = {}
        for finding in all_findings:
            if finding.get("line"):
                grouped.setdefault((finding["file"], finding["line"]), []).append(finding)
        comments = []
        for (path, line), findings in grouped.items():
            sections = [
                f"**{item['title']}** (`{item['severity']}`)\n\n{item['description']}\n\n"
                f"**Recommendation:** {item['recommendation']}"
                for item in findings
            ]
            comments.append({"path": path, "line": line, "body": "\n\n---\n\n".join(sections)})
        try:
            posted = await post_pull_request_review(
                repository, pr["number"], user_token, pr["head_sha"],
                f"CodeLens found {len(all_findings)} potential issue(s) in the added lines.", comments,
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
