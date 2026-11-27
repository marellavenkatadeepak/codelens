# 🐘 Neon Database Setup for CodeLens

This guide walks you through setting up a free Neon PostgreSQL database and connecting it to your Vercel deployment.

---

## 📋 Step 1: Create Neon Account & Project

### 1.1 Sign Up for Neon

1. Go to **https://neon.tech**
2. Click **Sign Up** (top right)
3. Sign in with:
   - GitHub (recommended - fastest)
   - Google
   - Or email

### 1.2 Create Your First Project

After signing in, Neon will prompt you to create your first project:

1. **Project name:** `codelens` (or any name you prefer)
2. **Region:** Choose closest to your users:
   - `US East (Ohio)` - for North America
   - `Europe (Frankfurt)` - for Europe
   - `Asia Pacific (Singapore)` - for Asia
3. **Postgres version:** 16 (default, latest stable)
4. Click **Create Project**

**✅ Your database is ready in seconds!**

---

## 🔗 Step 2: Get Your Connection String

### 2.1 Navigate to Connection Details

After project creation, you'll see the dashboard. Click the **"Connect"** button in the top navigation.

### 2.2 Copy the Connection String

You'll see a modal with connection details. Look for:

**Connection pooling toggle:**
- ✅ **Turn ON** "Connection pooling" (recommended for serverless)
- This gives you a pooled connection string via PgBouncer

**Copy the connection string:**
It will look like this:
```
postgresql://[username]:[password]@[host]/neondb?sslmode=require
```

**Example:**
```
postgresql://codelens_owner:npg_xxxxxxxxxxxx@ep-cool-cloud-12345678.us-east-2.aws.neon.tech/codelens?sslmode=require
```

**Important details in the string:**
- `username` - Your database user (usually project name + `_owner`)
- `password` - Auto-generated secure password (starts with `npg_`)
- `host` - Your Neon endpoint (includes region: us-east-2, eu-central-1, etc.)
- `database` - Default database name (`neondb` or your project name)
- `?sslmode=require` - SSL mode (required for secure connections)

### 2.3 Save the Connection String

**⚠️ IMPORTANT:** Copy this connection string somewhere safe. You'll need it in the next step.

**Security Note:** This connection string contains your password. Never commit it to git or share it publicly!

---

## 🔧 Step 3: Configure Vercel Environment Variables

### 3.1 Open Vercel Dashboard

1. Go to **https://vercel.com/dashboard**
2. Click on your **codelens** project
3. Click **Settings** tab (top)
4. Click **Environment Variables** (left sidebar)

### 3.2 Add DATABASE_URL

1. Click **Add New** button
2. Fill in the form:

   **Name (Key):**
   ```
   DATABASE_URL
   ```

   **Value:**
   ```
   [Paste your Neon connection string here]
   ```

   **Example:**
   ```
   postgresql://codelens_owner:npg_xxxxxxxxxxxx@ep-cool-cloud-12345678.us-east-2.aws.neon.tech/codelens?sslmode=require
   ```

   **Environment:**
   - ✅ Check **Production**
   - ✅ Check **Preview** (optional, recommended)
   - ✅ Check **Development** (optional, for local `vercel dev`)

3. Click **Save**

### 3.3 Add Optional Environment Variables

While you're here, you can also add:

#### **GEMINI_API_KEY** (Optional - Enables AI features)

1. Get your API key from: https://aistudio.google.com/app/apikey
2. Add new environment variable:
   - **Name:** `GEMINI_API_KEY`
   - **Value:** `[Your Gemini API key]`
   - **Environment:** Production, Preview

#### **GITHUB_TOKEN** (Optional - For private repos)

1. Create token at: https://github.com/settings/tokens
2. Select scope: `repo` (read access)
3. Add new environment variable:
   - **Name:** `GITHUB_TOKEN`
   - **Value:** `[Your GitHub token]`
   - **Environment:** Production, Preview

---

## 🚀 Step 4: Redeploy Your Application

After adding environment variables, you need to trigger a redeployment:

### Option A: Automatic (Recommended)

Just push any commit to trigger redeployment:

```bash
# Make a small change (or empty commit)
cd c:\projects\codelens-v1\codelens
git commit --allow-empty -m "trigger redeploy with Neon database"
git push origin main
```

### Option B: Manual

1. Go to Vercel Dashboard → Your Project
2. Click **Deployments** tab
3. Find the latest deployment
4. Click the **⋯** (three dots) menu
5. Click **Redeploy**
6. Confirm redeployment

**⏱️ Wait 2-5 minutes for deployment to complete**

---

## ✅ Step 5: Verify Everything Works

### 5.1 Automated Testing

Run the verification script:

```powershell
cd c:\projects\codelens-v1\codelens
.\verify-deployment.ps1
```

### 5.2 Manual Testing

**Test 1: Health Check**
```bash
curl https://codelens-rosy.vercel.app/api/health
```
Expected: `{"status":"ok","service":"codelens-api"}`

**Test 2: Create a Review**
```bash
curl -X POST https://codelens-rosy.vercel.app/api/reviews/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "code": "print(\"hello world\")",
    "language": "python",
    "title": "Test Review",
    "use_ai": false
  }'
```
Expected: JSON with review ID, score, and findings

**Test 3: List Reviews**
```bash
curl https://codelens-rosy.vercel.app/api/reviews
```
Expected: Array with the review you just created

**Test 4: Use the UI**
1. Go to https://codelens-rosy.vercel.app/
2. Paste some code
3. Click "Run code review"
4. Verify results appear
5. Check "History" tab to see saved reviews

---

## 📊 Neon Dashboard Features

### Monitor Your Database

1. Go to **https://console.neon.tech**
2. Select your **codelens** project
3. Explore:

**Dashboard Tab:**
- CPU usage
- Storage usage
- Active connections
- Query performance

**Branches Tab:**
- Create development branches (copy-on-write)
- Each branch is a separate database

**Tables Tab:**
- Browse your data
- Run SQL queries directly

**Settings Tab:**
- Manage compute resources
- Set up auto-suspend (saves resources)
- Configure backups

---

## 💰 Neon Free Tier Details

**What you get for free:**
- ✅ 10 GB storage
- ✅ Unlimited projects
- ✅ Unlimited branches
- ✅ Auto-suspend after 5 minutes of inactivity
- ✅ Always-available compute
- ✅ Point-in-time restore (30 days)

**Limits:**
- 1 GB RAM per compute
- 0.5 vCPU
- 100 hours of active compute time per month

**Perfect for:**
- Development
- Personal projects
- Portfolio applications
- Low-traffic production apps

**If you exceed limits:**
- Neon will notify you
- Upgrade to Pro plan ($19/month) for more resources

---

## 🔧 Troubleshooting

### "Connection refused" or "Could not connect"

**Check:**
1. Connection string is correct (no extra spaces)
2. SSL mode is included: `?sslmode=require`
3. Neon project is active (not suspended)

**Solution:**
- Go to Neon Console → Your Project
- Verify project status is "Active"
- Try copying connection string again

### "Database does not exist"

**Check:**
- Database name in connection string matches Neon database

**Solution:**
1. Go to Neon Console → Tables
2. Note the database name (usually `neondb` or your project name)
3. Update connection string with correct database name

### "Authentication failed"

**Check:**
- Password in connection string is correct
- No special characters causing issues

**Solution:**
1. Go to Neon Console → Dashboard → Connection Details
2. Click "Reset password"
3. Copy new connection string
4. Update Vercel environment variable

### Application works but data doesn't persist

**Check:**
- `DATABASE_URL` is set in Vercel (not just locally)
- Redeployment occurred after adding env var

**Solution:**
1. Verify env var in Vercel Dashboard → Settings → Environment Variables
2. Trigger redeploy (see Step 4)

### Neon database auto-suspends

**This is normal!**
- Free tier auto-suspends after 5 minutes of inactivity
- First request after suspension takes ~1-2 seconds to wake up
- Subsequent requests are fast

**To reduce wake-up time:**
- Upgrade to Pro plan for configurable suspend timeout
- Or accept the occasional cold start (perfectly fine for portfolio projects)

---

## 🔐 Security Best Practices

### Connection String Security

✅ **DO:**
- Store in Vercel environment variables
- Use pooled connection string for serverless
- Keep SSL mode enabled (`sslmode=require`)

❌ **DON'T:**
- Commit connection string to git
- Share connection string publicly
- Store in frontend environment variables (`NEXT_PUBLIC_*`)

### Database Access

✅ **DO:**
- Use least-privilege database users
- Rotate passwords periodically
- Monitor query logs for suspicious activity

❌ **DON'T:**
- Use root/admin credentials in application
- Disable SSL
- Expose database publicly without proper authentication

---

## 📈 Scaling Considerations

### When to Upgrade

Consider upgrading from free tier when:
- Storage exceeds 10 GB
- Compute hours exceed 100/month
- Need more than 0.5 vCPU / 1 GB RAM
- Want instant wake-up (no auto-suspend)
- Need dedicated compute

### Neon Pro Features

- Higher compute resources
- Configurable auto-suspend
- Read replicas
- Advanced connection pooling
- Priority support

**Pricing:** Starting at $19/month
**Details:** https://neon.tech/pricing

---

## 🎯 Success Checklist

Your Neon setup is complete when:

- [x] Created Neon account and project
- [x] Copied connection string (pooled, with SSL)
- [x] Added `DATABASE_URL` to Vercel environment variables
- [x] Redeployed Vercel application
- [ ] Health check returns 200 OK
- [ ] Can create and save code reviews
- [ ] Reviews persist and appear in history
- [ ] No connection errors in Vercel logs

---

## 🔗 Useful Links

- **Neon Console:** https://console.neon.tech
- **Neon Documentation:** https://neon.tech/docs
- **Neon Status:** https://neonstatus.com
- **Neon Community:** https://community.neon.tech
- **SQLAlchemy with Neon:** https://neon.tech/docs/guides/sqlalchemy

---

## 📞 Support Resources

**Neon Support:**
- Documentation: https://neon.tech/docs
- Discord: https://discord.gg/92vNTzKDGp
- GitHub: https://github.com/neondatabase/neon

**Your CodeLens Documentation:**
- Main Setup: `VERCEL_SETUP.md`
- Deployment Fixes: `DEPLOYMENT_FIXES.md`
- Verification Script: `verify-deployment.ps1`

---

**Next:** After completing this setup, your CodeLens application will be fully deployed and operational with persistent PostgreSQL storage! 🎉
