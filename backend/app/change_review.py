"""Stateless review of bounded diff hunks. No model calls, storage or code execution."""
import re

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from . import ratelimit
from .analyzer import RULES, detect_language

router = APIRouter()


class Patch(BaseModel):
    path: str = Field(min_length=1, max_length=300)
    diff: str = Field(max_length=10000)


class Change(BaseModel):
    files: list[Patch] = Field(min_length=1, max_length=8)


@router.post("/api/reviews/change")
def review_change(change: Change, request: Request):
    ratelimit.enforce(request, "change-review", 60, 60)
    findings = []
    count = 0
    for patch in change.files:
        language = detect_language(patch.path)
        line = 0
        for item in patch.diff.splitlines():
            hunk = re.match(r"^@@ -[0-9,]+ \+(\d+)", item)
            if hunk:
                line = int(hunk[1])
                continue
            if not line or not item.startswith(("+", " ")):
                continue
            if item.startswith("+"):
                count += 1
                for rule in RULES:
                    if "*" not in rule.languages and language not in rule.languages:
                        continue
                    if rule.pattern.search(item[1:1001]):
                        findings.append(dict(path=patch.path, line=line, title=rule.title,
                                             severity=rule.severity, advice=rule.recommendation))
                if re.search(r"(?:return\b.*[, ]|status(?:_code)?\s*[:=]\s*)5\d\d\b", item, re.I):
                    findings.append(dict(path=patch.path, line=line, title="Server error response added",
                                         severity="medium", advice="Verify when this path returns 5xx and test the healthy path."))
            line += 1
    findings.sort(key=lambda f: ["critical", "high", "medium", "low"].index(f["severity"]))
    return {"engine": "CodeLens", "lines": count, "findings": findings[:12], "total": len(findings)}
