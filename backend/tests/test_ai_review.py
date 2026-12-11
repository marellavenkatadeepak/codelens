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
