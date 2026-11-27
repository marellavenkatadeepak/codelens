# CodeLens Vercel Deployment - Issues Found & Fixed

## 🔍 Investigation Summary

Investigated the deployment at https://codelens-rosy.vercel.app/ to identify why the API wasn't working.

### Status
- ✅ **Frontend**: Loading correctly
- ❌ **Backend API**: Returning 404 errors

---

## 🐛 Root Cause Analysis

### Issue: Route Path Mismatch

**Problem:**
The FastAPI backend routes included the `/api` prefix (e.g., `/api/reviews/analyze`), but the Vercel rewrite configuration was stripping this prefix before routing to the backend service.

**Flow:**
1. Frontend requests: `GET /api/health`
2. Vercel rewrite matches `/api/(.*)` and routes to backend service
3. Backend receives: `GET /health` (prefix stripped)
4. Backend routes defined as: `/api/health` ❌
5. Result: **404 Not Found**

---

## ✅ Fixes Applied

### 1. Updated Backend Routes (`backend/app/main.py`)

**Changed FROM:**
```python
@app.post("/api/reviews/analyze")
@app.post("/api/reviews/github")
@app.get("/api/reviews")
@app.get("/api/reviews/{review_id}")
```

**Changed TO:**
```python
@app.post("/reviews/analyze")
@app.post("/reviews/github")
@app.get("/reviews")
@app.get("/reviews/{review_id}")
```

**Rationale:**
- Vercel's rewrite strips `/api` before forwarding to backend
- Backend should define routes without the prefix
- Public URLs remain unchanged (still `/api/reviews/analyze` etc.)

### 2. Frontend API Client Already Correct

The frontend (`frontend/lib/api.ts`) was already correctly configured:
- Uses `BACKEND_URL` binding for internal service communication
- Falls back to `localhost:8000` for local development
- Sends requests with `/api` prefix, which Vercel handles

---

## 🎯 How It Works Now

### Request Flow (Production)

```
1. User Browser
   ↓
   GET /api/reviews/analyze

2. Vercel Edge
   ↓
   Matches rewrite: /api/(.*)
   Routes to: backend service

3. Backend Service
   ↓
   Receives: POST /reviews/analyze
   Matches route: @app.post("/reviews/analyze")
   Returns: 200 OK with JSON

4. Response flows back to browser
```

### Service Communication

```
Frontend (Next.js)
   ↓ Uses BACKEND_URL binding
   ↓ (Injected by Vercel: internal backend URL)
Backend (FastAPI)
```

---

## 📋 Additional Notes

### Environment Variables Needed in Vercel

Configure these in your Vercel project settings:

1. **Required:**
   - `DATABASE_URL` - Use Vercel Postgres or external database
     - Current: `sqlite:///./codelens.db` (won't persist on Vercel)
     - Recommended: PostgreSQL connection string

2. **Optional:**
   - `GEMINI_API_KEY` - For AI-powered code review enhancement
   - `GITHUB_TOKEN` - For analyzing private repositories
   - `FRONTEND_ORIGIN` - Auto-configured by Vercel binding

### Database Consideration

⚠️ **Important:** SQLite won't work reliably on Vercel (serverless environment)

**Options:**
1. **Vercel Postgres** (Recommended)
   - Native integration
   - Set `DATABASE_URL` automatically

2. **External PostgreSQL**
   - Supabase, Railway, Neon, etc.
   - Manually set `DATABASE_URL`

3. **Keep SQLite for development only**
   - Works locally with `vercel dev`

---

## 🧪 Testing

### Local Testing
```bash
# Install Vercel CLI
npm i -g vercel

# Run locally (simulates production environment)
cd codelens
vercel dev
```

### After Deployment
Test these endpoints:
- `GET /api/health` - Should return `{"status":"ok","service":"codelens-api"}`
- `GET /api/reviews` - Should return array of reviews
- `POST /api/reviews/analyze` - Test code analysis

---

## 🚀 Deployment Checklist

- [x] Fixed route path mismatch in `backend/app/main.py`
- [x] Verified `vercel.json` configuration
- [x] Confirmed frontend binding configuration
- [ ] Set `DATABASE_URL` in Vercel environment variables
- [ ] Set `GEMINI_API_KEY` (optional) in Vercel
- [ ] Set `GITHUB_TOKEN` (optional) in Vercel
- [ ] Deploy and test
- [ ] Verify API endpoints work

---

## 📝 Files Modified

1. `backend/app/main.py` - Removed `/api` prefix from all route decorators
2. `vercel.json` - Already correct (created earlier)
3. `frontend/lib/api.ts` - Already correct (updated earlier)

---

## 🔄 Next Steps

1. **Commit these changes:**
   ```bash
   git add .
   git commit -m "fix: Remove /api prefix from FastAPI routes for Vercel compatibility"
   git push
   ```

2. **Configure environment variables in Vercel dashboard:**
   - Go to your project settings
   - Navigate to "Environment Variables"
   - Add `DATABASE_URL` with PostgreSQL connection string

3. **Trigger redeployment:**
   - Push will automatically trigger
   - Or manually trigger in Vercel dashboard

4. **Test the deployment:**
   - Visit `/api/health`
   - Try running a code review

---

## ✨ Expected Outcome

After deploying these changes:
- ✅ `/api/health` returns `{"status":"ok","service":"codelens-api"}`
- ✅ Code analysis works (paste code feature)
- ✅ GitHub repository analysis works
- ✅ Review history loads
- ✅ Database persists data (once PostgreSQL configured)
