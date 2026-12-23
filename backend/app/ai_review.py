import json
import httpx
from .config import settings

async def enrich_with_ai(code: str, language: str, findings: list[dict]) -> tuple[str, list[dict]]:
    """Optional Gemini enrichment. Falls back cleanly when no key/network is configured."""
    if not settings.gemini_api_key:
        return "AI enrichment is turned off for this deployment. Deterministic checks are still active.", findings
    prompt = f"Review this {language} code for correctness, security, performance and maintainability. Return ONLY JSON with keys summary (string) and additional_findings (array of objects with title,severity,category,line,description,recommendation). Do not repeat these existing findings: {json.dumps(findings)}. Code:\n```\n{code[:25000]}\n```"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    try:
        async with httpx.AsyncClient(timeout=35) as client:
            response = await client.post(url, json={"contents":[{"parts":[{"text":prompt}]}], "generationConfig":{"responseMimeType":"application/json"}})
            response.raise_for_status()
            raw = response.json()["candidates"][0]["content"]["parts"][0]["text"]
            data = json.loads(raw)
            return normalize_review(data, code[:25000], findings)
    except Exception as exc:
        return f"AI review unavailable ({type(exc).__name__}). Deterministic analysis results are shown.", findings


def normalize_review(data: dict, code: str, findings: list[dict]) -> tuple[str, list[dict]]:
    """Keep validated, unique suggestions alongside the original rule findings."""
    summary = data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        summary = "AI review completed."
    items = data.get("additional_findings")
    if not isinstance(items, list):
        return summary[:2000], findings

    def key(title, line):
        return " ".join(title.casefold().split()), line

    seen = {key(f["title"], f.get("line")) for f in findings}
    last_line = len(code.splitlines())
    extra = []
    for i, item in enumerate(items[:100]):
        if not isinstance(item, dict):
            continue
        fields = ("title", "description", "recommendation")
        if not all(isinstance(item.get(k), str) and item[k].strip() for k in fields):
            continue
        title = item["title"].strip()[:160]
        line = item.get("line")
        if line is not None and (type(line) is not int or not 1 <= line <= last_line):
            continue
        identity = key(title, line)
        if identity in seen:
            continue
        seen.add(identity)
        severity = str(item.get("severity")).lower()
        category = item.get("category")
        extra.append({
            "id": f"ai-{i}", "title": title, "line": line,
            "severity": severity if severity in {"critical", "high", "medium", "low"} else "medium",
            "category": category[:60] if isinstance(category, str) else "quality",
            "description": item["description"][:1000],
            "recommendation": item["recommendation"][:1000], "snippet": None,
        })
        if len(extra) == 20:
            break
    return summary[:2000], findings + extra
