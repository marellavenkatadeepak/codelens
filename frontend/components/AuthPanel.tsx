'use client';
import { useState, type FormEvent } from 'react';
import { Code2, LockKeyhole, Sparkles } from 'lucide-react';
import GithubIcon from './GithubIcon';
import { githubAuthUrl, login, register, type AuthUser } from '../lib/api';
import { setToken } from '../lib/auth';

export default function AuthPanel({ onAuth }: { onAuth: (user: AuthUser) => void }) {
  const [mode, setMode] = useState<'register' | 'login'>('register');
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function continueWithGithub() {
    setLoading(true);
    setError('');
    try {
      const { url } = await githubAuthUrl();
      window.location.href = url;
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start GitHub sign-in');
      setLoading(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      const data = mode === 'register'
        ? await register({ email, username, password })
        : await login({ email, password });
      setToken(data.access_token);
      onAuth(data.user);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  }

  return <main className="min-h-screen grid-bg flex items-center justify-center px-5 py-10">
    <div className="w-full max-w-md glass rounded-2xl p-6">
      <div className="mb-6 flex items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-violet-500/15 text-violet-300 ring-1 ring-violet-400/30"><Code2 size={22}/></div>
        <div>
          <div className="text-lg font-bold tracking-tight">CodeLens<span className="text-violet-300">.</span></div>
          <div className="text-[10px] uppercase tracking-[.22em] text-slate-500">Intelligent code review</div>
        </div>
      </div>

      <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-violet-400/20 bg-violet-400/10 px-3 py-1.5 text-[11px] text-violet-200"><Sparkles size={13}/> Sign in to save your reviews</div>

      <div className="mb-4 flex rounded-xl bg-[#0d111c] p-1">
        <button type="button" onClick={() => setMode('register')} className={`flex-1 rounded-lg px-3 py-2 text-xs transition ${mode==='register' ? 'bg-[#252b3b] text-white' : 'text-slate-500 hover:text-slate-300'}`}>Create account</button>
        <button type="button" onClick={() => setMode('login')} className={`flex-1 rounded-lg px-3 py-2 text-xs transition ${mode==='login' ? 'bg-[#252b3b] text-white' : 'text-slate-500 hover:text-slate-300'}`}>Log in</button>
      </div>

      <button type="button" disabled={loading} onClick={continueWithGithub} className="mb-4 flex w-full items-center justify-center gap-2 rounded-xl border border-line bg-white/[.03] px-4 py-3 text-sm font-medium text-slate-200 transition hover:bg-white/[.07] disabled:cursor-not-allowed disabled:opacity-50">
        <GithubIcon size={16}/> Continue with GitHub
      </button>

      <div className="mb-4 flex items-center gap-3 text-[10px] uppercase tracking-wider text-slate-600"><span className="h-px flex-1 bg-line"/> or use email <span className="h-px flex-1 bg-line"/></div>

      <form onSubmit={submit} className="space-y-3">
        {mode === 'register' && <label className="block">
          <span className="mb-1 block text-[11px] text-slate-400">Username</span>
          <input required minLength={3} maxLength={50} value={username} onChange={e => setUsername(e.target.value)} placeholder="deepak" className="w-full rounded-lg border border-line bg-[#0d111c] px-3 py-2.5 text-xs outline-none focus:border-violet-400/60"/>
        </label>}
        <label className="block">
          <span className="mb-1 block text-[11px] text-slate-400">Email</span>
          <input required type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com" className="w-full rounded-lg border border-line bg-[#0d111c] px-3 py-2.5 text-xs outline-none focus:border-violet-400/60"/>
        </label>
        <label className="block">
          <span className="mb-1 block text-[11px] text-slate-400">Password</span>
          <input required type="password" minLength={mode==='register' ? 8 : 1} value={password} onChange={e => setPassword(e.target.value)} placeholder="At least 8 characters" className="w-full rounded-lg border border-line bg-[#0d111c] px-3 py-2.5 text-xs outline-none focus:border-violet-400/60"/>
        </label>
        <button disabled={loading} className="flex w-full items-center justify-center gap-2 rounded-xl bg-violet-500 px-4 py-3 text-sm font-semibold text-white transition hover:bg-violet-400 disabled:cursor-not-allowed disabled:opacity-50">
          {loading ? 'Please wait…' : mode === 'register' ? 'Create account' : 'Log in'}
        </button>
      </form>

      {error && <div className="mt-3 rounded-lg border border-rose-400/20 bg-rose-400/5 p-3 text-xs text-rose-300">{error}</div>}

      <div className="mt-5 flex items-start gap-2 rounded-lg border border-line bg-white/[.02] p-3 text-[10px] leading-5 text-slate-500">
        <LockKeyhole size={13} className="mt-0.5 shrink-0 text-violet-300"/>
        <span>Passwords are hashed with bcrypt. Your review history is private to your account. GitHub sign-in connects your repositories and keeps your access token encrypted.</span>
      </div>
    </div>
  </main>;
}
