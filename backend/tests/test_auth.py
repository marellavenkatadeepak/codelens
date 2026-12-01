import atexit
import os
import tempfile
from urllib.parse import parse_qs, urlparse

_db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_db_file.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_db_file.name}"
os.environ["JWT_SECRET"] = "test-secret"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app.auth import decrypt_secret, encrypt_secret
from app.database import engine, get_db
from app.main import app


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
