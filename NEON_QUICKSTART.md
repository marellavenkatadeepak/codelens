# ⚡ Neon Database - Quick Setup (5 Minutes)

## 🎯 Follow These Steps

### 1️⃣ Create Neon Database (2 min)

1. Go to **https://neon.tech**
2. Click **Sign Up** → Sign in with **GitHub**
3. Create project:
   - Name: `codelens`
   - Region: Choose closest to you
   - Click **Create Project**

### 2️⃣ Copy Connection String (1 min)

1. Click **"Connect"** button (top navigation)
2. Toggle **"Connection pooling"** to **ON** ✅
3. **Copy the entire connection string**

It looks like:
```
postgresql://user:password@host/database?sslmode=require
```

### 3️⃣ Add to Vercel (1 min)

1. Go to **https://vercel.com/dashboard**
2. Click your **codelens** project
3. Go to **Settings** → **Environment Variables**
4. Click **Add New**:
   - **Name:** `DATABASE_URL`
   - **Value:** [Paste your Neon connection string]
   - **Environments:** Check all three ✅
5. Click **Save**

### 4️⃣ Redeploy (1 min)

```powershell
cd c:\projects\codelens-v1\codelens
git commit --allow-empty -m "Add Neon database"
git push origin main
```

### 5️⃣ Test (Wait 3 minutes, then test)

```powershell
.\verify-deployment.ps1
```

Or visit: **https://codelens-rosy.vercel.app/api/health**

---

## ✅ Done!

Your app is now deployed with persistent PostgreSQL storage.

📖 **Need detailed instructions?** See `NEON_SETUP_GUIDE.md`

🐛 **Having issues?** See troubleshooting section in `NEON_SETUP_GUIDE.md`
