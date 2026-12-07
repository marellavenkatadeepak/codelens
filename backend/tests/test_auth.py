import atexit
import os
import tempfile
from urllib.parse import parse_qs, urlparse

_db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_db_file.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_db_file.name}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["CODELENS_DISABLE_WORKER"] = "1"
os.environ["CODELENS_SKIP_MIGRATIONS"] = "1"
os.environ["RATE_LIMIT_AUTH"] = "1000"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

import app.main as main_module
import app.review_service as review_service
from app.auth import decrypt_secret, encrypt_secret
from app.database import engine, get_db
from app.main import app
from app.models import User
from app.pull_request import added_lines, patch_view


def _cleanup_test_db():
    engine.dispose()
    if os.path.exists(_db_file.name):
        os.remove(_db_file.name)


atexit.register(_cleanup_test_db)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client():
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register(client, email, username):
    response = client.post("/api/auth/register", json={"email": email, "username": username, "password": "supersecret1"})
    assert response.status_code == 200, response.text
    return response.json()


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_register_and_login(client):
    data = register(client, "alice@example.com", "alice")
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "alice@example.com"
    assert data["user"]["username"] == "alice"

    wrong = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong-password"})
    assert wrong.status_code == 401

    ok = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "supersecret1"})
    assert ok.status_code == 200
    assert ok.json()["user"]["id"] == data["user"]["id"]

    me = client.get("/api/auth/me", headers=auth_headers(data["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_reviews_are_private_to_each_user(client):
    alice = register(client, "bob@example.com", "bob")
    carol = register(client, "carol@example.com", "carol")
    payload = {"code": "API_KEY = 'abcdefghijkl'\n", "language": "python", "title": "My review", "use_ai": False}

    created = client.post("/api/reviews/analyze", json=payload, headers=auth_headers(alice["access_token"]))
    assert created.status_code == 200, created.text
    review_id = created.json()["id"]

    alice_list = client.get("/api/reviews", headers=auth_headers(alice["access_token"]))
    carol_list = client.get("/api/reviews", headers=auth_headers(carol["access_token"]))
    assert [item["id"] for item in alice_list.json()] == [review_id]
    assert carol_list.json() == []

    assert client.get(f"/api/reviews/{review_id}", headers=auth_headers(alice["access_token"])).status_code == 200
    assert client.get(f"/api/reviews/{review_id}", headers=auth_headers(carol["access_token"])).status_code == 404


def test_review_endpoints_require_auth(client):
    assert client.get("/api/reviews").status_code == 401
    assert client.post("/api/reviews/analyze", json={"code": "x = 1", "language": "python"}).status_code == 401


def test_provider_tokens_are_encrypted_at_rest():
    token = "gho_supersecretprovidertoken"
    encrypted = encrypt_secret(token)
    assert token not in encrypted
    assert decrypt_secret(encrypted) == token


def test_github_oauth_rejects_invalid_state(client):
    response = client.get("/api/auth/github/callback", params={"code": "abc", "state": "tampered"},
                          follow_redirects=False)
    assert response.status_code == 307
    assert "error=" in response.headers["location"]


def test_github_signin_creates_user_and_lists_repos(client, monkeypatch):
    async def fake_exchange(code):
        assert code == "valid-code"
        return "gho_test_token"

    async def fake_profile(token):
        assert token == "gho_test_token"
        return {"id": 424242, "login": "octocat", "email": "octocat@example.com"}

    async def fake_repos(token):
        assert token == "gho_test_token"
        return [{
            "id": 1,
            "full_name": "octocat/Hello-World",
            "name": "Hello-World",
            "private": False,
            "language": "Python",
            "description": "My first repo on GitHub",
        }]

    monkeypatch.setattr(main_module, "exchange_code_for_token", fake_exchange)
    monkeypatch.setattr(main_module, "fetch_authenticated_user", fake_profile)
    monkeypatch.setattr(main_module, "fetch_user_repositories", fake_repos)

    start = client.get("/api/auth/github/start")
    assert start.status_code == 200
    authorize_url = start.json()["url"]
    assert authorize_url.startswith("https://github.com/login/oauth/authorize")
    state = parse_qs(urlparse(authorize_url).query)["state"][0]
    assert "codelens_oauth_state" in start.cookies

    callback = client.get("/api/auth/github/callback", params={"code": "valid-code", "state": state},
                          follow_redirects=False)
    assert callback.status_code == 307
    target = callback.headers["location"]
    assert "#token=" in target
    token = parse_qs(urlparse(target).fragment)["token"][0]

    profile = client.get("/api/auth/me", headers=auth_headers(token))
    assert profile.status_code == 200
    assert profile.json()["github_login"] == "octocat"

    repos = client.get("/api/github/repos", headers=auth_headers(token))
    assert repos.status_code == 200
    assert repos.json()[0]["full_name"] == "octocat/Hello-World"


def test_github_link_attaches_identity_to_existing_account(client, monkeypatch):
    account = register(client, "linker@example.com", "linker")

    async def fake_exchange(code):
        return "gho_link_token"

    async def fake_profile(token):
        return {"id": 777777, "login": "linker-gh", "email": "linker@example.com"}

    monkeypatch.setattr(main_module, "exchange_code_for_token", fake_exchange)
    monkeypatch.setattr(main_module, "fetch_authenticated_user", fake_profile)

    start = client.get("/api/auth/github/link", headers=auth_headers(account["access_token"]))
    assert start.status_code == 200
    state = parse_qs(urlparse(start.json()["url"]).query)["state"][0]
    callback = client.get("/api/auth/github/callback", params={"code": "link-code", "state": state},
                          follow_redirects=False)
    assert callback.status_code == 307
    token = parse_qs(urlparse(callback.headers["location"]).fragment)["token"][0]

    profile = client.get("/api/auth/me", headers=auth_headers(token))
    assert profile.json()["id"] == account["user"]["id"]
    assert profile.json()["github_login"] == "linker-gh"


def test_patch_added_lines_are_mapped_to_new_file_lines():
    patch = "@@ -1,2 +1,4 @@\n old line\n+API_KEY = 'abcdefghijk'\n context line\n+return eval(user_input)\n"
    rendered, line_map = patch_view(patch)
    assert "API_KEY" in rendered
    assert line_map[2] == 1
    assert line_map[3] == 2
    assert line_map[5] == 4
    added = added_lines(patch)
    assert [(position, new_line) for position, new_line, _ in added] == [(3, 2), (5, 4)]


def test_pull_request_review_maps_findings_and_posts_comments(client, monkeypatch):
    account = register(client, "pr-reviewer@example.com", "pr-reviewer")
    db = TestingSessionLocal()
    user = db.query(User).filter(User.email == "pr-reviewer@example.com").first()
    user.github_access_token = encrypt_secret("gho_pr_token")
    db.add(user)
    db.commit()
    db.close()

    patch = "@@ -1,1 +1,2 @@\n-old\n+API_KEY = 'abcdefghijk'\n+return eval(user_input)\n"

    async def fake_fetch(repository, pull_number, access_token):
        assert access_token == "gho_pr_token"
        assert pull_number == 7
        return (
            {
                "number": 7,
                "title": "Add login",
                "repository": repository,
                "url": "https://github.com/octocat/Hello-World/pull/7",
                "head_sha": "abc123",
                "base_ref": "main",
                "head_ref": "feature",
            },
            [{"path": "app.py", "status": "modified", "additions": 2, "deletions": 1, "patch": patch}],
        )

    posted = {}

    async def fake_post(repository, pull_number, access_token, head_sha, body, comments):
        posted.update({"repository": repository, "head_sha": head_sha, "comments": comments})
        return {"posted": len(comments), "id": 99}

    monkeypatch.setattr(review_service, "fetch_pull_request", fake_fetch)
    monkeypatch.setattr(review_service, "post_pull_request_review", fake_post)

    response = client.post(
        "/api/reviews/pull-request",
        json={"repository": "octocat/Hello-World", "pull_number": 7, "use_ai": False, "post_comments": True},
        headers=auth_headers(account["access_token"]),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["pull_request"]["number"] == 7
    assert {f["line"] for f in body["findings"]} == {1, 2}
    assert all(f["file"] == "app.py" for f in body["findings"])
    assert body["diff_files"][0]["line_map"]["3"] == 1
    assert body["posted_comments"]["posted"] == 2
    assert posted["head_sha"] == "abc123"
    assert "Recommendation" in posted["comments"][0]["body"]

    saved = client.get(f"/api/reviews/{body['id']}", headers=auth_headers(account["access_token"]))
    assert saved.status_code == 200
    assert saved.json()["pull_request"]["number"] == 7
    assert saved.json()["diff_files"][0]["path"] == "app.py"


def test_security_headers_are_set(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"


def test_auth_rate_limit_returns_429(client, monkeypatch):
    from app import ratelimit

    ratelimit.LIMITER.reset()
    monkeypatch.setenv("RATE_LIMIT_AUTH", "2")
    payload = {"email": "nobody@example.com", "password": "wrong-password"}
    for _ in range(2):
        assert client.post("/api/auth/login", json=payload).status_code == 401
    blocked = client.post("/api/auth/login", json=payload)
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers
    ratelimit.LIMITER.reset()


def test_login_sets_httponly_cookies_and_cookie_auth_works(client):
    register(client, "cookie@example.com", "cookie")
    client.cookies.clear()

    response = client.post("/api/auth/login", json={"email": "cookie@example.com", "password": "supersecret1"})
    assert response.status_code == 200
    set_cookie = " ".join(response.headers.get_list("set-cookie"))
    assert "codelens_token=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "codelens_csrf=" in set_cookie

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "cookie@example.com"


def test_cookie_mutations_require_csrf_header(client):
    register(client, "csrf@example.com", "csrf")
    blocked = client.post("/api/auth/logout")
    assert blocked.status_code == 403
    assert "CSRF" in blocked.json()["detail"]

    csrf = client.cookies.get("codelens_csrf")
    assert csrf
    ok = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert ok.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_cross_origin_writes_are_rejected(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_rate_limiter_counters_are_shared_across_instances():
    from app import ratelimit
    from app.database import engine as db_engine

    ratelimit.LIMITER.reset()
    first = ratelimit.RateLimiter()
    second = ratelimit.RateLimiter()
    first.configure(db_engine)
    second.configure(db_engine)
    key = "shared:counter"
    assert first.allow(key, 2, 60) == (True, 0)
    assert second.allow(key, 2, 60) == (True, 0)
    allowed, retry_after = first.allow(key, 2, 60)
    assert allowed is False
    assert retry_after >= 1
    ratelimit.LIMITER.reset()
