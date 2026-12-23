import asyncio

from app.ai_review import enrich_with_ai
from app.config import settings


def test_missing_key_fallback_stays_user_facing(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")

    summary, findings = asyncio.run(enrich_with_ai("print('hi')", "python", []))

    assert findings == []
    assert "turned off" in summary
    assert "backend/.env" not in summary
    assert "GEMINI_API_KEY" not in summary


def test_provider_fixtures(monkeypatch):
    """Measure valid result retention on a synthetic two-line code sample."""
    import json
    import httpx

    original = {"title": "Naming", "line": 1}
    candidate = {"title": "Unused", "line": 2, "description": "Unused assignment",
                 "recommendation": "Remove assignment", "severity": "high"}
    scenarios = [
        ([candidate], ["Unused"]),
        ([None, candidate], ["Unused"]),
        ([candidate, dict(candidate, title=" UNUSED ")], ["Unused"]),
        ([dict(candidate, title="Naming", line=1)], []),
        ([dict(candidate, line=3)], []),
        ([dict(candidate, line=True)], []),
        ([dict(candidate, description="")], []),
        ([dict(candidate, line=0)], []),
        ([dict(candidate, severity=None)], ["Unused"]),
        ([], []),
        ([dict(candidate, title=str(i)) for i in range(25)], list(map(str, range(20)))),
    ]
    monkeypatch.setattr(settings, "gemini_api_key", "test-only")
    failures = []
    for index, (items, expected) in enumerate(scenarios):
        async def respond(self, url, **kwargs):
            data = json.dumps({"summary": "ok", "additional_findings": items})
            return httpx.Response(200, request=httpx.Request("POST", "https://example.invalid"),
                                  json={"candidates": [{"content": {"parts": [{"text": data}]}}]})
        monkeypatch.setattr(httpx.AsyncClient, "post", respond)
        summary, findings = asyncio.run(enrich_with_ai("a = 1\nb = 2", "python", [original]))
        if (summary != "ok" or findings[0] != original
                or [item["title"] for item in findings[1:]] != expected):
            failures.append(index)
    assert failures == []
