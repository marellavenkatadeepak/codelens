import httpx
from .config import settings
from .analyzer import detect_language

async def fetch_repository_files(full_name: str) -> list[dict]:
    headers = {"Accept":"application/vnd.github+json", "X-GitHub-Api-Version":"2022-11-28"}
    if settings.github_token: headers["Authorization"] = f"Bearer {settings.github_token}"
    async with httpx.AsyncClient(timeout=25, headers=headers, follow_redirects=True) as client:
        repo = await client.get(f"https://api.github.com/repos/{full_name}")
        repo.raise_for_status()
        branch = repo.json().get("default_branch", "main")
        tree = await client.get(f"https://api.github.com/repos/{full_name}/git/trees/{branch}?recursive=1")
        tree.raise_for_status()
        files = []
        for item in tree.json().get("tree", []):
            path = item.get("path", "")
            if item.get("type") != "blob" or item.get("size", 0) > 80_000: continue
            if path.endswith((".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rb")) and not any(x in path for x in ["node_modules/", ".venv/", "dist/", "build/"]):
                content = await client.get(f"https://raw.githubusercontent.com/{full_name}/{branch}/{path}")
                if content.is_success:
                    files.append({"path":path, "code":content.text[:80000], "language":detect_language(path)})
            if len(files) >= 12: break
        return files
