import json
import httpx
from .config import settings

async def enrich_with_ai(code: str, language: str, findings: list[dict]) -> tuple[str, list[dict]]:
    """Optional Gemini enrichment. Falls back cleanly when no key/network is configured."""
    if not settings.gemini_api_key:
        return "AI enrichment is disabled. Add GEMINI_API_KEY to backend/.env to enable it; deterministic checks are still active.", findings
    prompt = f"Review this {language} code for correctness, security, performance and maintainability. Return ONLY JSON with keys summary (string) and additional_findings (array of objects with title,severity,category,line,description,recommendation). Do not repeat these existing findings: {json.dumps(findings)}. Code:\n```\n{code[:25000]}\n```"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    try:
        async with httpx.AsyncClient(timeout=35) as client:
            response = await client.post(url, json={"contents":[{"parts":[{"text":prompt}]}], "generationConfig":{"responseMimeType":"application/json"}})
            response.raise_for_status()
            raw = response.json()["candidates"][0]["content"]["parts"][0]["text"]
            data = json.loads(raw)
            extra = []
            for i, item in enumerate(data.get("additional_findings", [])[:20]):
                severity = item.get("severity", "medium").lower()
                if severity not in {"critical", "high", "medium", "low"}: severity = "medium"
                extra.append({"id":f"ai-{i}", "title":str(item.get("title","AI finding"))[:160], "severity":severity,
                    "category":str(item.get("category","quality"))[:60], "line":item.get("line"),
                    "description":str(item.get("description",""))[:1000], "recommendation":str(item.get("recommendation","Review this finding manually."))[:1000], "snippet":None})
            return str(data.get("summary", "AI review completed."))[:2000], findings + extra
    except Exception as exc:
        return f"AI review unavailable ({type(exc).__name__}). Deterministic analysis results are shown.", findings
