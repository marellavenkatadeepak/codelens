"""GitHub pull-request diff helpers for line-accurate reviews."""
import re

import httpx

from .github import GITHUB_API, _headers

HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def _line_map_for_patch(patch: str) -> tuple[str, dict[int, int]]:
    """Return rendered patch text and a position -> new-file-line lookup."""
    rendered: list[str] = []
    line_map: dict[int, int] = {}
    new_line: int | None = None
    for raw in patch.splitlines():
        match = HUNK_HEADER.match(raw)
        if match:
            new_line = int(match.group(1))
            rendered.append(raw)
            continue
        if new_line is None:
            rendered.append(raw)
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            rendered.append(raw)
            line_map[len(rendered)] = new_line
            new_line += 1
        elif raw.startswith("-") and not raw.startswith("---"):
            rendered.append(raw)
        else:
            rendered.append(raw)
            line_map[len(rendered)] = new_line
            new_line += 1
    return "\n".join(rendered), line_map


def patch_view(patch: str) -> tuple[str, dict[int, int]]:
    """Public wrapper used by the API to return a renderable diff with line numbers."""
    return _line_map_for_patch(patch)


def added_lines(patch: str) -> list[tuple[int, int, str]]:
    """Extract added lines as (position, new_file_line, source)."""
    rendered, line_map = _line_map_for_patch(patch)
    result = []
    for position, line in enumerate(rendered.splitlines(), 1):
        if line.startswith("+") and not line.startswith("+++"):
            result.append((position, line_map.get(position), line[1:]))
    return result


async def fetch_pull_request(repository: str, pull_number: int, access_token: str) -> tuple[dict, list[dict]]:
    async with httpx.AsyncClient(timeout=30, headers=_headers(access_token)) as client:
        response = await client.get(f"{GITHUB_API}/repos/{repository}/pulls/{pull_number}")
        response.raise_for_status()
        pr = response.json()
        files_response = await client.get(
            f"{GITHUB_API}/repos/{repository}/pulls/{pull_number}/files",
            params={"per_page": 100},
        )
        files_response.raise_for_status()
        files = files_response.json()
    return (
        {
            "number": pr.get("number", pull_number),
            "title": pr.get("title", f"Pull request #{pull_number}"),
            "repository": repository,
            "url": pr.get("html_url", f"https://github.com/{repository}/pull/{pull_number}"),
            "head_sha": pr.get("head", {}).get("sha", ""),
            "base_ref": pr.get("base", {}).get("ref", ""),
            "head_ref": pr.get("head", {}).get("ref", ""),
        },
        [
            {
                "path": item["filename"],
                "status": item.get("status", "modified"),
                "additions": item.get("additions", 0),
                "deletions": item.get("deletions", 0),
                "patch": item.get("patch", ""),
            }
            for item in files
            if item.get("filename")
        ],
    )


async def post_pull_request_review(repository: str, pull_number: int, access_token: str,
                                   head_sha: str, body: str, comments: list[dict]) -> dict:
    if not comments:
        return {"posted": 0}
    payload = {
        "commit_id": head_sha,
        "body": body,
        "event": "COMMENT",
        "comments": [
            {
                "path": comment["path"],
                "line": comment["line"],
                "side": "RIGHT",
                "body": comment["body"],
            }
            for comment in comments
            if comment.get("path") and comment.get("line")
        ],
    }
    if not payload["comments"]:
        return {"posted": 0}
    async with httpx.AsyncClient(timeout=30, headers=_headers(access_token)) as client:
        response = await client.post(
            f"{GITHUB_API}/repos/{repository}/pulls/{pull_number}/reviews",
            json=payload,
        )
        response.raise_for_status()
        return {"posted": len(payload["comments"]), "id": response.json().get("id")}


__all__ = ["added_lines", "patch_view", "fetch_pull_request", "post_pull_request_review"]
