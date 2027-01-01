import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from app.ai_review import enrich_with_ai
from app.config import settings


def test_missing_key_fallback_stays_user_facing(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")

    summary, findings = asyncio.run(enrich_with_ai("print('hi')", "python", []))

    assert findings == []
    assert "turned off" in summary
    assert "backend/.env" not in summary
    assert "GEMINI_API_KEY" not in summary


@pytest.mark.parametrize("case", [
    "timeout", "bad_json", "missing_candidates", "http_error", "null_list",
    "partial", "negative_line", "past_end", "duplicate", "unknown_severity",
    "valid",
])
def test_static_results_survive_provider_response(monkeypatch, case):
    """Check static-result retention independently of model finding quality."""
    monkeypatch.setattr(settings, "gemini_api_key", "test-only")
    base = {"id": "static-1", "line": 1, "title": "Existing finding"}
    valid = {"line": 1, "title": "Suggestion", "severity": "low"}
    extras = {
        "null_list": None,
        "partial": [valid, None],
        "negative_line": [dict(valid, line=-1)],
        "past_end": [dict(valid, line=9)],
        "duplicate": [base.copy(), base.copy()],
        "unknown_severity": [dict(valid, severity="other")],
    }.get(case, [valid])
    raw = json.dumps({"summary": "Reviewed", "additional_findings": extras})
    if case == "bad_json":
        raw = "{"
    payload = {"candidates": [{"content": {"parts": [{"text": raw}]}}]}
    response = httpx.Response(
        503 if case == "http_error" else 200,
        request=httpx.Request("POST", "https://example.invalid"),
        json={} if case == "missing_candidates" else payload,
    )
    post = AsyncMock(return_value=response)
    if case == "timeout":
        post.side_effect = httpx.ReadTimeout("simulated timeout")
    monkeypatch.setattr(httpx.AsyncClient, "post", post)

    summary, results = asyncio.run(enrich_with_ai("x = 1", "python", [base.copy()]))
    post.assert_awaited_once()
    assert results[0] == base
    if case in {"timeout", "bad_json", "missing_candidates", "http_error", "null_list"}:
        assert results == [base]
        assert "unavailable" in summary
    if case in {"valid", "unknown_severity"}:
        assert summary == "Reviewed"
        assert len(results) == 2
        assert results[1]["severity"] == ("low" if case == "valid" else "medium")
