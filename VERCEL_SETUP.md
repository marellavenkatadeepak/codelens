# Vercel Deployment Setup Guide

## 📋 Prerequisites Checklist

Before deploying, ensure you have:
- [ ] Vercel account (sign up at https://vercel.com)
- [ ] GitHub repository connected to Vercel
- [ ] PostgreSQL database (Vercel Postgres, Supabase, Neon, etc.)

---

## 🗄️ Database Setup (Required)

### Option 1: Vercel Postgres (Recommended)

1. Go to your Vercel project dashboard
2. Navigate to **Storage** tab
3. Click **Create Database**
4. Select **Postgres**
5. Choose your region (closest to your users)
6. Click **Create**
7. Vercel automatically sets `DATABASE_URL` environment variable

### Option 2: External PostgreSQL

**Supabase (Free tier available):**
1. Go to https://supabase.com
2. Create new project
3. Copy the connection string from Settings → Database
4. Format: `postgresql://postgres:[password]@[host]:5432/postgres`

**Neon (Free tier available):**
1. Go to https://neon.tech
2. Create new project
3. Copy the connection string
4. Format: `postgresql://[user]:[password]@[host]/[dbname]?sslmode=require`

**Railway:**
1. Go to https://railway.app
2. Create new Postgres database
3. Copy the connection string from Variables tab

---

## 🔐 Environment Variables Setup

Configure these in Vercel project settings:

### 1. Navigate to Environment Variables
- Vercel Dashboard → Your Project → Settings → Environment Variables

### 2. Add Required Variables

#### **DATABASE_URL** (Required)
- **Key:** `DATABASE_URL`
- **Value:** Your PostgreSQL connection string
- **Environment:** Production, Preview, Development

**Example:**
```
postgresql://user:password@hostname.postgres.database.azure.com:5432/codelens?sslmode=require
```

#### **GEMINI_API_KEY** (Optional - Enables AI features)
- **Key:** `GEMINI_API_KEY`
- **Value:** Your Google Gemini API key
- **Environment:** Production, Preview
- **Get key:** https://aistudio.google.com/app/apikey

#### **GITHUB_TOKEN** (Optional - For private repos)
- **Key:** `GITHUB_TOKEN`
- **Value:** Your GitHub personal access token
- **Environment:** Production, Preview
- **Scopes needed:** `repo` (read access)
- **Create token:** https://github.com/settings/tokens

#### **FRONTEND_ORIGIN** (Auto-configured)
- Automatically set by Vercel binding
- No manual configuration needed

---

## 🚀 Deployment Steps

### Initial Deployment

1. **Push your code:**
   ```bash
   git add .
   git commit -m "Configure for Vercel deployment"
   git push origin main
   ```

2. **Vercel auto-deploys:**
   - Detects `vercel.json`
   - Builds both services
   - Deploys to production

3. **Monitor deployment:**
   - Go to Vercel Dashboard → Deployments
   - Watch build logs for each service
   - Wait for "Ready" status

### Redeployment

Vercel automatically redeploys on every push to main branch.

**Manual redeploy:**
- Vercel Dashboard → Deployments → ⋯ → Redeploy

---

## ✅ Verification

### Quick Check

After deployment completes, test these URLs:

1. **Frontend:**
   ```
   https://your-project.vercel.app/
   ```
   Should load the CodeLens UI

2. **Backend Health:**
   ```
   https://your-project.vercel.app/api/health
   ```
   Should return: `{"status":"ok","service":"codelens-api"}`

3. **Reviews API:**
   ```
   https://your-project.vercel.app/api/reviews
   ```
   Should return: `[]` (empty array initially)

### Automated Verification

Run the included PowerShell script:

```powershell
.\verify-deployment.ps1
```

Or manually test with curl:

```bash
# Health check
curl https://your-project.vercel.app/api/health

# Test code analysis
curl -X POST https://your-project.vercel.app/api/reviews/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "code": "print(\"hello world\")",
    "language": "python",
    "title": "Test Review",
    "use_ai": false
  }'
```

---

## 🐛 Troubleshooting

### Backend returns 404

**Symptoms:**
- `/api/health` returns 404
- Code analysis fails

**Solutions:**
1. Check deployment logs in Vercel dashboard
2. Ensure `vercel.json` is at repository root
3. Verify backend service built successfully
4. Check that routes don't have `/api` prefix in `main.py`

### Database connection errors

**Symptoms:**
- API works but can't save/retrieve reviews
- Errors about database connection

**Solutions:**
1. Verify `DATABASE_URL` is set correctly
2. Check database credentials are valid
3. Ensure database allows connections from Vercel IPs
4. For PostgreSQL, verify SSL mode is configured
5. Test connection string locally first

### CORS errors

**Symptoms:**
- Browser console shows CORS errors
- Frontend can't reach backend

**Solutions:**
1. Check `FRONTEND_ORIGIN` environment variable
2. Verify CORS middleware configuration in `main.py`
3. Ensure domain is correct in allowed origins

### Build failures

**Check these:**
1. **Backend build:**
   - `requirements.txt` is complete
   - Python version compatible (3.12)
   - No import errors in logs

2. **Frontend build:**
   - `package.json` dependencies install
   - No TypeScript errors
   - Next.js builds successfully

---

## 📊 Monitoring

### View Logs

**Real-time logs:**
- Vercel Dashboard → Your Project → Logs
- Filter by service (backend/frontend)

**Build logs:**
- Vercel Dashboard → Deployments → Click deployment → Build logs

### Performance

**Check metrics:**
- Vercel Dashboard → Analytics
- Monitor response times
- Track error rates

---

## 🔄 Local Development

Test the Vercel environment locally:

```bash
# Install Vercel CLI
npm i -g vercel

# Run locally (simulates production)
vercel dev
```

This will:
- Start both services
- Inject binding environment variables
- Simulate production routing
- Use local database (SQLite)

---

## 📝 Project Structure

```
codelens/
├── vercel.json              # Vercel multi-service config
├── backend/
│   ├── app/
│   │   ├── main.py         # FastAPI app (routes WITHOUT /api prefix)
│   │   ├── config.py       # Settings & env vars
│   │   └── ...
│   ├── requirements.txt    # Python dependencies
│   └── Dockerfile          # For local Docker (not used by Vercel)
├── frontend/
│   ├── app/                # Next.js app directory
│   ├── lib/
│   │   └── api.ts          # API client (uses BACKEND_URL binding)
│   ├── package.json        # Node dependencies
│   └── next.config.mjs     # Next.js config
└── DEPLOYMENT_FIXES.md     # Issue analysis & fixes
```

---

## 🎯 Key Concepts

### Services

Each service (backend/frontend) is built and deployed independently:
- **Backend:** Python FastAPI service
- **Frontend:** Next.js React application

### Bindings

The frontend service has a binding to the backend:
```json
"bindings": [{
  "type": "service",
  "service": "backend",
  "format": "url",
  "env": "BACKEND_URL"
}]
```

This injects `BACKEND_URL` environment variable with the internal backend URL.

### Rewrites

Public routing is handled by top-level rewrites:
```json
"rewrites": [
  { "source": "/api/(.*)", "destination": { "service": "backend" } },
  { "source": "/(.*)", "destination": { "service": "frontend" } }
]
```

- `/api/*` → routes to backend (strips `/api` prefix)
- `/*` → routes to frontend (catch-all)

---

## 🔗 Useful Links

- **Vercel Services Docs:** https://vercel.com/docs/services
- **FastAPI on Vercel:** https://vercel.com/docs/frameworks/fastapi
- **Next.js on Vercel:** https://vercel.com/docs/frameworks/nextjs
- **Environment Variables:** https://vercel.com/docs/projects/environment-variables
- **Vercel Postgres:** https://vercel.com/docs/storage/vercel-postgres

---

## 🆘 Support

If issues persist:

1. **Check deployment logs** in Vercel dashboard
2. **Review `DEPLOYMENT_FIXES.md`** for detailed troubleshooting
3. **Run `verify-deployment.ps1`** to identify failing endpoints
4. **Test locally** with `vercel dev` to isolate issues

---

## ✨ Success Checklist

Your deployment is fully working when:

- [ ] Frontend loads at your Vercel URL
- [ ] `/api/health` returns 200 OK
- [ ] Can analyze pasted code
- [ ] Can analyze GitHub repositories
- [ ] Reviews are saved and persist
- [ ] Can view review history
- [ ] No CORS errors in browser console
- [ ] AI features work (if `GEMINI_API_KEY` is set)
