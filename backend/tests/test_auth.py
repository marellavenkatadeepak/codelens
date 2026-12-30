from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import social
import app.main as main_module
import app.review_service as review_service
from app.auth import decrypt_secret, encrypt_secret
from app.database import engine, get_db
from app.main import app
from app.models import User
from app.pull_request import added_lines, patch_view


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


@pytest.fixture
def provider(monkeypatch):
    for key in ("GOOGLE", "GITHUB"):
        monkeypatch.setenv(key + "_CLIENT_ID", "test-id")
        monkeypatch.setenv(key + "_CLIENT_SECRET", "test-only-secret" * 3)
    monkeypatch.setattr(social, "ORIGIN", "http://testserver")
    options = {"email": "demo@example.org", "verified": True, "subject": "1234"}

    def exchange(request):
        if request.method == "POST":
            assert b"code_verifier=" in request.content
            return httpx.Response(200, json={"access_token": "test-provider-token"})
        assert request.headers["Authorization"] == "Bearer test-provider-token"
        if request.url.path == "/user":
            data = {"id": options["subject"], "login": "demo"}
        elif request.url.path == "/user/emails":
            data = [{"primary": True, "verified": options["verified"], "email": options["email"]}]
        else:
            data = {"sub": options["subject"], "email": options["email"],
                    "email_verified": options["verified"], "name": "Demo"}
        return httpx.Response(200, json=data)

    real_client = httpx.Client
    monkeypatch.setattr(social.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(exchange), **kw))
    return options


def start(client, name, action="start"):
    path = f"/api/auth/{name}/{action}"
    if action == "start":
        response = client.get(path, follow_redirects=False)
        url = response.headers["location"]
    else:
        response = client.post(path, headers={"X-CSRF-Token": client.cookies[social.auth.CSRF_COOKIE]})
        url = response.json()["url"]
    assert "httponly" in response.headers["set-cookie"].lower()
    query = parse_qs(urlsplit(url).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == [f"http://testserver/api/auth/{name}/callback"]
    assert ("repo" in query["scope"][0].split()) == (action == "repositories")
    return query["state"][0]


def finish(client, name, state, code="valid"):
    result = client.get(f"/api/auth/{name}/callback", params={"state": state, "code": code}, follow_redirects=False)
    assert result.status_code == 303
    assert "token" not in result.headers["location"]
    return result.headers["location"].split("signin=")[1]


@pytest.mark.parametrize("name", ["google", "github"])
def test_login(client, provider, name):
    provider["email"] = name + "@example.org"
    assert name in client.get("/api/auth/providers").json()
    state = start(client, name)
    assert finish(client, name, state + "x") == "expired"
    assert finish(client, name, state) == "expired"
    assert finish(client, name, start(client, name), "") == "cancelled"
    provider["verified"] = False
    assert finish(client, name, start(client, name)) == "failed"
    assert client.get("/api/auth/me").status_code == 401
    provider["verified"] = True
    assert finish(client, name, start(client, name)) == "success"
    user = client.get("/api/auth/me").json()
    assert user["email"] == provider["email"]
    assert user.get("role") != "admin"
    client.cookies.clear()
    provider["email"] = "changed@example.org"
    assert finish(client, name, start(client, name)) == "success"
    assert client.get("/api/auth/me").json()["id"] == user["id"]


def test_explicit_link(client, provider):
    provider.update(subject="987654", email="existing@example.org")
    data = {"email": provider["email"], "password": "password42", "username": "existing"}
    user = client.post("/api/auth/register", json=data).json()["user"]
    assert finish(client, "google", start(client, "google")) == "existing"
    state = start(client, "google", "link")
    client.cookies.clear()
    assert finish(client, "google", state) == "expired"
    assert client.post("/api/auth/login", json={"email": data["email"], "password": data["password"]}).status_code == 200
    assert finish(client, "google", start(client, "google", "link")) == "linked"
    assert "google" in client.get("/api/auth/connections").json()
    client.cookies.clear()
    assert finish(client, "google", start(client, "google")) == "success"
    assert client.get("/api/auth/me").json()["id"] == user["id"]


def test_repository_consent(client, provider, monkeypatch):
    provider.update(subject="918273", email="repo-test@example.org")
    assert finish(client, "github", start(client, "github")) == "success"
    account = client.get("/api/auth/me").json()
    assert client.get("/api/github/repos").status_code == 409
    assert finish(client, "github", start(client, "github", "repositories")) == "linked"
    assert client.get("/api/auth/me").json()["id"] == account["id"]
    with TestingSessionLocal() as db:
        token = db.get(User, account["id"]).github_access_token
        assert token != "test-provider-token"
        assert decrypt_secret(token) == "test-provider-token"

    async def repos(token):
        assert token == "test-provider-token"
        return []

    monkeypatch.setattr(main_module, "fetch_user_repositories", repos)
    assert client.get("/api/github/repos").json() == []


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


def test_wrong_provider_and_csrf(client, provider):
    assert finish(client, "github", start(client, "google")) == "expired"
    assert client.get("/api/auth/unknown/start", follow_redirects=False).headers["location"].endswith("signin=unavailable")
    provider.update(email="csrf-check@example.org", subject="99999993")
    assert finish(client, "github", start(client, "github")) == "success"
    assert client.post("/api/auth/google/link").status_code == 403


def test_firebase_google(client, monkeypatch):
    import time
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from app import firebase_google as fb

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setenv("FIREBASE_WEB_API_KEY", "public-test-config")
    monkeypatch.setattr(fb, "public_key", lambda kid: key.public_key())
    monkeypatch.setattr(social, "ORIGIN", "http://testserver")
    now = int(time.time())
    profile = {"aud": fb.PROJECT, "iss": "https://securetoken.google.com/" + fb.PROJECT,
               "sub": "uid", "iat": now, "auth_time": now, "exp": now + 600,
               "email_verified": True, "email": "fresh-google@example.org",
               "firebase": {"sign_in_provider": "google.com", "identities": {"google.com": ["123456"]}}}

    def exchange(origin=social.ORIGIN, link=False, **changes):
        token = jwt.encode({**profile, **changes}, key, algorithm="RS256", headers={"kid": "test"})
        return client.post("/api/auth/firebase", json={"idToken": token, "link": link},
                           headers={"Origin": origin, "X-CSRF-Token": client.cookies.get(social.auth.CSRF_COOKIE, "")})

    assert client.get("/api/auth/firebase").json()["projectId"] == fb.PROJECT
    assert exchange(origin="https://example.org").status_code == 403
    for invalid in ({"aud": "other"}, {"email_verified": False}, {"auth_time": now - 600},
                    {"firebase": {**profile["firebase"], "sign_in_provider": "password"}}):
        assert exchange(**invalid).status_code == 401
    assert exchange().json() == {"status": "success"}
    assert "google" in client.get("/api/auth/connections").json()
    assert exchange(link=True).json() == {"status": "linked"}
    client.cookies.clear()
    profile["firebase"]["identities"]["google.com"] = ["other"]
    assert exchange().json() == {"status": "existing"}


def test_change_review(client):
    body = {"files": [{"path": "health.py", "diff": "@@ -1 +1,2 @@\n-return 200\n+# TODO synthetic\n+return {}, 503"}]}
    result = client.post("/api/reviews/change", json=body)
    assert result.status_code == 200
    assert result.json()["lines"] == 2
    assert result.json()["findings"][0]["line"] == 2
    assert "synthetic" not in result.text
    assert client.post("/api/reviews/change", json={"files": []}).status_code == 422
