from datetime import datetime
from pydantic import BaseModel, Field

class AnalyzeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=100_000)
    language: str = "python"
    title: str = "Untitled review"
    use_ai: bool = True

class GitHubRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=300, pattern=r"^[\w.-]+/[\w.-]+$")
    use_ai: bool = True

class Finding(BaseModel):
    id: str
    title: str
    severity: str
    category: str
    line: int | None = None
    description: str
    recommendation: str
    snippet: str | None = None

class ReviewOut(BaseModel):
    id: int
    title: str
    source: str
    source_ref: str
    language: str
    score: int
    findings: list[dict]
    summary: str
    created_at: datetime
    class Config:
        from_attributes = True
