from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class AnalyzeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=100_000)
    language: str = "python"
    title: str = "Untitled review"
    use_ai: bool = True

class GitHubRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=300, pattern=r"^[\w.-]+/[\w.-]+$")
    use_ai: bool = True

class PullRequestRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=300, pattern=r"^[\w.-]+/[\w.-]+$")
    pull_number: int = Field(gt=0, le=100000)
    use_ai: bool = True
    post_comments: bool = False

class GitHubRepo(BaseModel):
    id: int
    full_name: str
    name: str
    private: bool
    language: str | None = None
    description: str = ""

class Finding(BaseModel):
    id: str
    title: str
    severity: str
    category: str
    line: int | None = None
    file: str | None = None
    description: str
    recommendation: str
    snippet: str | None = None

class UserCreate(BaseModel):
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=72)

class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=72)

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    username: str
    github_login: str | None = None
    created_at: datetime

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    source: str
    source_ref: str
    language: str
    score: int
    findings: list[dict]
    meta: dict = {}
    summary: str
    created_at: datetime
