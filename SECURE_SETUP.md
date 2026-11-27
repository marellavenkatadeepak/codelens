# 🔐 Secure Configuration Guide

## ⚠️ IMPORTANT: Credential Security

**NEVER:**
- ❌ Share credentials in chat, email, or messages
- ❌ Commit credentials to git (even private repos)
- ❌ Store credentials in frontend code
- ❌ Expose credentials in browser console

**ALWAYS:**
- ✅ Use environment variables
- ✅ Keep `.env` files in `.gitignore`
- ✅ Rotate credentials if accidentally exposed
- ✅ Use separate credentials for dev/prod

---

## 🎯 What CodeLens Needs

### Required:
1. **PostgreSQL Database** - Neon Postgres connection string

### Optional:
2. **Gemini API Key** - For AI code review features
3. **GitHub Token** - For private repository analysis

---

## 📋 Step-by-Step Secure Setup

### 1️⃣ Get Neon Postgres Connection String

1. Go to **https://console.neon.tech**
2. If you don't have a project yet:
   - Click **Create Project**
   - Name: `codelens`
   - Region: Choose closest to you
   - Click **Create**

3. After project is created (or if you already have one):
   - Click the **"Connect"** button (top navigation)
   - Toggle **"Connection pooling"** to **ON** ✅
   - Copy the connection string

**It should look like:**
```
postgresql://codelens_owner:npg_xxxxxxxxxxxx@ep-cool-cloud-12345.us-east-2.aws.neon.tech/codelens?sslmode=require
```

**What you have vs what you need:**

| What You Have | What You Need |
|---------------|---------------|
| `AWS_ENDPOINT_URL_S3=...` | `DATABASE_URL=postgresql://...` |
| Neon **Storage** (S3) | Neon **Postgres** (Database) |
| For file uploads | For storing reviews |

---

### 2️⃣ Rotate Any Exposed Credentials

Since you shared S3 credentials publicly, rotate them:

1. Go to **https://console.neon.tech**
2. Select your project
3. Navigate to **Storage** (if you're using it)
4. Delete or rotate the exposed credentials
5. Create new ones (keep them secret this time!)

**Note:** Since CodeLens doesn't use S3 storage, you can ignore these credentials entirely.

---

### 3️⃣ Configure Vercel Securely

1. Go to **https://vercel.com/dashboard**
2. Select your **codelens** project
3. Go to **Settings** → **Environment Variables**

4. Add **DATABASE_URL**:
   - Click **Add New**
   - **Name:** `DATABASE_URL`
   - **Value:** Paste your Neon Postgres connection string
   - **Environments:** Check all three ✅
   - Click **Save**

5. **(Optional)** Add **GEMINI_API_KEY**:
   - Get from: https://aistudio.google.com/app/apikey
   - **Name:** `GEMINI_API_KEY`
   - **Value:** Your API key
   - **Environments:** Production, Preview
   - Click **Save**

6. **(Optional)** Add **GITHUB_TOKEN**:
   - Create at: https://github.com/settings/tokens
   - Scope: `repo` (read access)
   - **Name:** `GITHUB_TOKEN`
   - **Value:** Your token
   - **Environments:** Production, Preview
   - Click **Save**

---

### 4️⃣ Set Up Local Development (Optional)

For local development with real database:

1. Copy the example file:
   ```powershell
   cd c:\projects\codelens-v1\codelens\backend
   copy .env.example .env
   ```

2. Open `backend/.env` and fill in:
   ```env
   DATABASE_URL="postgresql://your_user:your_pass@your_host.neon.tech/codelens?sslmode=require"
   GEMINI_API_KEY="your_key_here"
   GITHUB_TOKEN="your_token_here"
   FRONTEND_ORIGIN="http://localhost:3000"
   ```

3. Verify `.env` is in `.gitignore`:
   ```powershell
   # Check if .env is ignored
   git check-ignore backend/.env
   ```
   Should output: `backend/.env`

---

## 🛡️ Security Best Practices

### Environment Variables

**Local Development:**
```
backend/.env          ← Your secrets (git-ignored)
backend/.env.example  ← Template (committed to git, no secrets)
```

**Production (Vercel):**
- Set in Vercel Dashboard → Environment Variables
- Never in code or config files
- Separate values for Production/Preview/Development

### Credential Rotation Schedule

- **Immediately:** If credential is exposed publicly
- **Quarterly:** Rotate all production credentials
- **On departure:** Rotate if team member leaves
- **After breach:** Rotate all potentially affected credentials

### Access Control

- Use least-privilege credentials
- Separate credentials for different environments
- Monitor access logs regularly
- Revoke unused credentials

---

## ✅ Verification Checklist

Before deploying:

- [ ] Got Neon **Postgres** connection string (not S3)
- [ ] Added `DATABASE_URL` to Vercel environment variables
- [ ] No credentials committed to git
- [ ] `.env` files are in `.gitignore`
- [ ] Rotated any accidentally exposed credentials
- [ ] Optional: Added `GEMINI_API_KEY` for AI features
- [ ] Optional: Added `GITHUB_TOKEN` for private repos

After deploying:

- [ ] Run `.\verify-deployment.ps1`
- [ ] Test health endpoint: `/api/health`
- [ ] Create a test review through UI
- [ ] Verify review persists in database
- [ ] Check Vercel function logs for errors

---

## 🚨 If Credentials Are Compromised

### Immediate Actions:

1. **Revoke/Rotate** the exposed credential
2. **Review access logs** for unauthorized usage
3. **Check for data breaches** (unauthorized access)
4. **Create new credentials** with different values
5. **Update all services** using the old credential
6. **Document the incident** for future reference

### Where to Rotate:

| Service | Rotation Location |
|---------|------------------|
| Neon Postgres | console.neon.tech → Settings → Reset Password |
| Gemini API | aistudio.google.com → Delete & Create New |
| GitHub Token | github.com/settings/tokens → Delete & Create New |
| Neon Storage | console.neon.tech → Storage → Rotate Credentials |

---

## 📞 Need Help?

**If you're stuck on getting the Postgres connection string:**
1. Watch this: https://neon.tech/docs/get-started-with-neon
2. Or see: `NEON_SETUP_GUIDE.md` in this repo
3. Or see: `NEON_QUICKSTART.md` for fast setup

**If you're unsure about security:**
1. See: `VERCEL_SETUP.md` → Security Best Practices section
2. Never share credentials in chat or public forums
3. When in doubt, rotate the credential

---

## 🎯 Quick Reference

**What you need for CodeLens:**

| Variable | Required? | Where to Get |
|----------|-----------|--------------|
| `DATABASE_URL` | ✅ Yes | console.neon.tech → Connect → Copy Postgres URL |
| `GEMINI_API_KEY` | ⚪ Optional | aistudio.google.com/app/apikey |
| `GITHUB_TOKEN` | ⚪ Optional | github.com/settings/tokens |

**Where to set them:**

- **Local:** `backend/.env` (git-ignored)
- **Vercel:** Dashboard → Settings → Environment Variables

---

**Remember:** Security is not paranoia - it's professional responsibility. Keep your credentials safe! 🔐
