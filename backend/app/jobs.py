"""Small durable job queue for long-running repository reviews.

The worker runs in-process and claims jobs from the database, so no external
broker is required for local/demo deployments. Set CODELENS_DISABLE_WORKER=1
to run the API without polling (useful in tests or serverless environments).
"""
import asyncio
import logging
import os
import threading
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from . import review_service
from .database import SessionLocal
from .models import Job

logger = logging.getLogger(__name__)
POLL_SECONDS = 0.75
_stop_event = threading.Event()
_worker_thread: threading.Thread | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def job_to_dict(job: Job) -> dict:
    return {
        "id": job.id,
        "kind": job.kind,
        "status": job.status,
        "payload": job.payload or {},
        "result": job.result,
        "review_id": job.review_id,
        "error": job.error,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }


def enqueue_job(db: Session, user_id: int, kind: str, payload: dict) -> Job:
    job = Job(
        id=uuid.uuid4().hex,
        user_id=user_id,
        kind=kind,
        status="queued",
        payload=payload,
        created_at=_now(),
        updated_at=_now(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def _claim_next() -> dict | None:
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.status == "queued").order_by(Job.created_at).first()
        if not job:
            return None
        job.status = "running"
        job.updated_at = _now()
        db.commit()
        return {"id": job.id, "user_id": job.user_id, "kind": job.kind, "payload": dict(job.payload or {})}
    finally:
        db.close()


def _finish(job_id: str, status: str, *, result: dict | None = None,
            review_id: int | None = None, error: str | None = None) -> None:
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if not job:
            return
        job.status = status
        job.result = result
        job.review_id = review_id
        job.error = error
        job.updated_at = _now()
        db.commit()
    finally:
        db.close()


async def _execute(kind: str, user_id: int, payload: dict) -> dict:
    db = SessionLocal()
    try:
        if kind == "github_scan":
            return await review_service.scan_github(
                db, user_id, payload["repository"], payload.get("use_ai", True)
            )
        if kind == "pull_request":
            return await review_service.review_pull_request(
                db, user_id, payload["repository"], int(payload["pull_number"]),
                payload.get("use_ai", True), payload.get("post_comments", False),
            )
        raise ValueError(f"Unknown job kind: {kind}")
    finally:
        db.close()


def process_one() -> bool:
    """Claim and execute at most one queued job. Returns True if a job ran."""
    claimed = _claim_next()
    if not claimed:
        return False
    try:
        result = asyncio.run(_execute(claimed["kind"], claimed["user_id"], claimed["payload"]))
        _finish(claimed["id"], "completed", result=result, review_id=result.get("id"))
    except Exception as exc:
        logger.exception("Background job %s failed", claimed["id"])
        _finish(claimed["id"], "failed", error=f"{type(exc).__name__}: {exc}"[:1000])
    return True


def _worker_loop() -> None:
    while not _stop_event.is_set():
        try:
            worked = process_one()
        except Exception:
            logger.exception("Unexpected error in background worker")
            worked = False
        if not worked:
            _stop_event.wait(POLL_SECONDS)


def start_worker() -> None:
    global _worker_thread
    if os.getenv("CODELENS_DISABLE_WORKER") == "1":
        return
    if _worker_thread and _worker_thread.is_alive():
        return
    _stop_event.clear()
    _worker_thread = threading.Thread(target=_worker_loop, name="codelens-worker", daemon=True)
    _worker_thread.start()


def stop_worker() -> None:
    _stop_event.set()
    if _worker_thread and _worker_thread.is_alive():
        _worker_thread.join(timeout=2)


__all__ = ["enqueue_job", "job_to_dict", "process_one", "start_worker", "stop_worker"]
