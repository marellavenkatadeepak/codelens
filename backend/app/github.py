import base64

import httpx

from .analyzer import detect_language
from .config import settings

GITHUB_API = "https://api.github.com"


def _headers(access_token: str | None = None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = access_token or settings.github_token
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


async def exchange_code_for_token(code: str) -> str:
    """Exchange a short-lived OAuth code for a GitHub access token."""
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.post(
            "https://github.com/login/oauth/access_token",
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret,
                "code": code,
                "redirect_uri": settings.github_oauth_redirect_uri,
            },
            headers={"Accept": "application/json"},
        )
        response.raise_for_status()
        payload = response.json()
    token = payload.get("access_token")
    if not token:
        detail = payload.get("error_description") or payload.get("error") or "GitHub OAuth exchange failed"
        raise RuntimeError(detail)
    return token


async def fetch_authenticated_user(access_token: str) -> dict:
    async with httpx.AsyncClient(timeout=25, headers=_headers(access_token)) as client:
        response = await client.get(f"{GITHUB_API}/user")
        response.raise_for_status()
        return response.json()


async def fetch_user_repositories(access_token: str, limit: int = 100) -> list[dict]:
    """List repositories visible to the connected GitHub account."""
    async with httpx.AsyncClient(timeout=25, headers=_headers(access_token)) as client:
        response = await client.get(
            f"{GITHUB_API}/user/repos",
            params={
                "per_page": min(max(limit, 1), 100),
                "sort": "updated",
                "affiliation": "owner,collaborator,organization_member",
            },
        )
        response.raise_for_status()
        items = response.json()
    return [
        {
            "id": item["id"],
            "full_name": item["full_name"],
            "name": item["name"],
            "private": item["private"],
            "language": item.get("language"),
            "description": item.get("description") or "",
        }
        for item in items
        if item.get("full_name")
    ]


async def fetch_repository_files(full_name: str, access_token: str | None = None) -> list[dict]:
    async with httpx.AsyncClient(timeout=25, headers=_headers(access_token), follow_redirects=True) as client:
        repo = await client.get(f"{GITHUB_API}/repos/{full_name}")
        repo.raise_for_status()
        branch = repo.json().get("default_branch", "main")
        tree = await client.get(f"{GITHUB_API}/repos/{full_name}/git/trees/{branch}?recursive=1")
        tree.raise_for_status()
        files = []
        for item in tree.json().get("tree", []):
            path = item.get("path", "")
            if item.get("type") != "blob" or item.get("size", 0) > 80_000:
                continue
            if path.endswith((".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rb")) and not any(
                skip in path for skip in ["node_modules/", ".venv/", "dist/", "build/"]
            ):
                contents = await client.get(f"{GITHUB_API}/repos/{full_name}/contents/{path}", params={"ref": branch})
                if not contents.is_success:
                    continue
                payload = contents.json()
                raw = payload.get("content", "")
                code = base64.b64decode(raw).decode("utf-8", errors="replace") if payload.get("encoding") == "base64" else raw
                files.append({
                    "path": path,
                    "language": detect_language(path),
                    "code": code[:80_000],
                })
                if len(files) >= 12:
                    break
    return files
