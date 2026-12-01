import atexit
import os
import tempfile

_db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_db_file.close()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_db_file.name}")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("CODELENS_DISABLE_WORKER", "1")
os.environ.setdefault("CODELENS_SKIP_MIGRATIONS", "1")

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

import app.jobs as jobs
import app.review_service as review_service
from app.database import engine, get_db
from app.main import app


def _cleanup():
    engine.dispose()
    if os.environ.get("DATABASE_URL", "").endswith(_db_file.name) and os.path.exists(_db_file.name):
        os.remove(_db_file.name)


atexit.register(_cleanup)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _client():
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def _register(client, email, username):
    response = client.post("/api/auth/register", json={
        "email": email, "username": username, "password": "supersecret1",
    })
    assert response.status_code == 200, response.text
    return response.json()


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_job_endpoints_require_auth():
    client = _client()
    assert client.post("/api/jobs/github", json={"repository": "octocat/Hello-World"}).status_code == 401
    assert client.get("/api/jobs").status_code == 401
    assert client.get("/api/jobs/anything").status_code == 401


def test_github_job_is_queued_processed_and_private(monkeypatch):
    client = _client()
    account = _register(client, "job-owner@example.com", "job-owner")
    other = _register(client, "job-other@example.com", "job-other")

    queued = client.post("/api/jobs/github", json={
        "repository": "octocat/Hello-World", "use_ai": False,
    }, headers=_headers(account["access_token"]))
    assert queued.status_code == 202, queued.text
    body = queued.json()
    assert body["status"] == "queued"
    job_id = body["id"]

    assert client.get(f"/api/jobs/{job_id}", headers=_headers(other["access_token"])).status_code == 404

    async def fake_scan(db, user_id, repository, use_ai):
        return {"id": 55, "score": 91, "findings": [], "summary": "done", "files_scanned": 3}

    monkeypatch.setattr(review_service, "scan_github", fake_scan)
    assert jobs.process_one() is True
    assert jobs.process_one() is False

    completed = client.get(f"/api/jobs/{job_id}", headers=_headers(account["access_token"]))
    assert completed.status_code == 200
    payload = completed.json()
    assert payload["status"] == "completed"
    assert payload["review_id"] == 55
    assert payload["result"]["score"] == 91

    listed = client.get("/api/jobs", headers=_headers(account["access_token"]))
    assert [item["id"] for item in listed.json()] == [job_id]
    assert client.get("/api/jobs", headers=_headers(other["access_token"])).json() == []


def test_failed_job_records_error(monkeypatch):
    client = _client()
    account = _register(client, "job-fail@example.com", "job-fail")

    queued = client.post("/api/jobs/pull-request", json={
        "repository": "octocat/Hello-World", "pull_number": 9, "use_ai": False,
    }, headers=_headers(account["access_token"]))
    assert queued.status_code == 202
    job_id = queued.json()["id"]

    async def broken_scan(*args, **kwargs):
        raise RuntimeError("GitHub is unavailable")

    monkeypatch.setattr(review_service, "review_pull_request", broken_scan)
    assert jobs.process_one() is True

    failed = client.get(f"/api/jobs/{job_id}", headers=_headers(account["access_token"]))
    assert failed.json()["status"] == "failed"
    assert "GitHub is unavailable" in failed.json()["error"]
