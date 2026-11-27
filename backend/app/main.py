from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import desc
from .config import settings
from .database import Base, engine, get_db
from .models import Review
from .schemas import AnalyzeRequest, GitHubRequest
from .analyzer import analyze_code
from .ai_review import enrich_with_ai
from .github import fetch_repository_files

Base.metadata.create_all(bind=engine)
app = FastAPI(title="CodeLens API", version="1.0.0", description="AI-assisted code review and static analysis API")
allowed_origins = list({origin.rstrip("/") for origin in [settings.frontend_origin, "http://localhost:3000"] if origin})
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
def health(): return {"status":"ok", "service":"codelens-api"}

async def save_review(db: Session, title: str, source: str, source_ref: str, language: str, result: dict, ai_summary: str = ""):
    review = Review(title=title, source=source, source_ref=source_ref, language=language, score=result["score"], findings=result["findings"], summary=(ai_summary + " " + result["summary"]).strip())
    db.add(review); db.commit(); db.refresh(review)
    return review

@app.post("/api/reviews/analyze")
async def analyze(request: AnalyzeRequest, db: Session = Depends(get_db)):
    result = analyze_code(request.code, request.language)
    ai_summary = ""
    if request.use_ai: ai_summary, result["findings"] = await enrich_with_ai(request.code, request.language, result["findings"])
    weights = {"critical":25,"high":15,"medium":8,"low":3}
    result["score"] = max(0, 100 - sum(weights.get(f["severity"],0) for f in result["findings"]))
    review = await save_review(db, request.title, "paste", "", request.language, result, ai_summary)
    return {"id":review.id,"title":review.title,"score":review.score,"findings":review.findings,"summary":review.summary,"counts":result["counts"]}

@app.post("/api/reviews/github")
async def analyze_github(request: GitHubRequest, db: Session = Depends(get_db)):
    try: files = await fetch_repository_files(request.repository)
    except Exception as exc: raise HTTPException(status_code=400, detail=f"Could not read repository: {type(exc).__name__}. Check that it is public or configure GITHUB_TOKEN.")
    if not files: raise HTTPException(status_code=422, detail="No supported source files found in the repository.")
    all_findings, summaries, scores = [], [], []
    for file in files:
        result = analyze_code(file["code"], file["language"])
        ai_summary = ""
        if request.use_ai: ai_summary, result["findings"] = await enrich_with_ai(file["code"], file["language"], result["findings"])
        for finding in result["findings"]:
            finding["file"] = file["path"]
            all_findings.append(finding)
        summaries.append(f"{file['path']}: {result['summary']}"); scores.append(result["score"])
    score = round(sum(scores)/len(scores))
    result = {"score":score,"findings":all_findings,"summary":f"Reviewed {len(files)} source file(s). " + " ".join(summaries[:5])}
    review = await save_review(db, request.repository, "github", request.repository, "mixed", result)
    return {"id":review.id,"title":review.title,"score":review.score,"findings":review.findings,"summary":review.summary,"files_scanned":len(files)}

@app.get("/api/reviews")
def list_reviews(limit: int = 20, db: Session = Depends(get_db)):
    return db.query(Review).order_by(desc(Review.created_at)).limit(min(max(limit,1),100)).all()

@app.get("/api/reviews/{review_id}")
def get_review(review_id: int, db: Session = Depends(get_db)):
    review = db.get(Review, review_id)
    if not review: raise HTTPException(status_code=404, detail="Review not found")
    return review
