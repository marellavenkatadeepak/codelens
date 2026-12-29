'use client';
import { useState, type FormEvent } from 'react';
import { Code2, LockKeyhole } from 'lucide-react';
import GithubIcon from './GithubIcon';
import { login, register, startGithubSignIn, type AuthUser } from '../lib/api';

export default function AuthPanel({ onAuth }: { onAuth: (user: AuthUser) => void }) {
  const [fixed, setFixed] = useState(false);
  const [mode, setMode] = useState<'register' | 'login'>('register');
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  function continueWithGithub() {
    setError('');
    setLoading(true);
    startGithubSignIn();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      const data = mode === 'register'
        ? await register({ email, username, password })
        : await login({ email, password });
      onAuth(data.user);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  }

  return <main className="cl-auth cl-entry">
    <aside className="cl-poster" aria-label="Example review">
      <span>CODELENS / STATIC ANALYSIS</span>
      <svg aria-hidden="true" viewBox="0 0 360 200" fill="none" stroke="currentColor" strokeWidth="2">
        {Array.from({length:15},(_,i)=><path key={i} transform={`translate(${i*5} 0)`} d="M89 25 17 100 89 175 M172 7 116 193 M199 25 271 100 199 175"/>)}
      </svg>
      <strong>Review<br/>line by line.</strong>
      <div className="review-demo">
        <div>Example · cart.py</div>
        <pre aria-live="polite"><code>{'def total(items):'}<mark data-fixed={fixed} key={String(fixed)}>{fixed ? '+   return sum(items)' : '−   return sum(set(items))'}</mark></code></pre>
        <p>{fixed ? 'Both $5 items count. The total is $10.' : 'A set drops duplicate prices. Two $5 items ring up as $5.'}</p>
        <button type="button" onClick={()=>setFixed(!fixed)}>{fixed ? 'Show original' : 'Preview fix'}</button>
      </div>
    </aside>
    <div className="cl-auth-frame">
      <div className="cl-auth-brand">
        <span className="cl-mark"><Code2 size={18}/></span>
        <div>
          <div className="cl-wordmark">CodeLens</div>
          <div className="cl-hint">Code review</div>
        </div>
      </div>

      <div className="cl-auth-copy">
        <h1>{mode === 'register' ? 'Create your account' : 'Welcome back'}</h1>
        <p>Review snippets, repositories and pull requests. Every finding maps to a line and a fix.</p>
      </div>

      <div className="tab-tray" role="tablist">
        <button type="button" role="tab" aria-selected={mode === 'register'} onClick={() => setMode('register')} className={`tab${mode === 'register' ? ' is-active' : ''}`}>Create account</button>
        <button type="button" role="tab" aria-selected={mode === 'login'} onClick={() => setMode('login')} className={`tab${mode === 'login' ? ' is-active' : ''}`}>Log in</button>
      </div>

      <button type="button" disabled={loading} onClick={continueWithGithub} className="key key-block">
        <GithubIcon size={15}/> Continue with GitHub
      </button>

      <div className="cl-divider">or use email</div>

      <form onSubmit={submit} className="cl-auth-form">
        {mode === 'register' && <label className="cl-field">
          <span>Username</span>
          <input required minLength={3} maxLength={50} value={username} onChange={e => setUsername(e.target.value)} placeholder="deepak" className="cl-input"/>
        </label>}
        <label className="cl-field">
          <span>Email</span>
          <input required type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com" autoComplete="email" className="cl-input"/>
        </label>
        <label className="cl-field">
          <span>Password</span>
          <input required type="password" minLength={mode === 'register' ? 8 : 1} value={password} onChange={e => setPassword(e.target.value)} placeholder="At least 8 characters" autoComplete={mode === 'register' ? 'new-password' : 'current-password'} className="cl-input"/>
        </label>
        <button disabled={loading} className="key key-primary key-block">
          {loading ? 'Please wait…' : mode === 'register' ? 'Create account' : 'Log in'}
        </button>
      </form>

      {error && <div className="cl-error">{error}</div>}

      <div className="cl-auth-note">
        <LockKeyhole size={13}/>
        <span>Passwords are hashed with bcrypt. Your review history is private to your account. GitHub sign-in keeps your access token encrypted.</span>
      </div>
    </div>
  </main>;
}
