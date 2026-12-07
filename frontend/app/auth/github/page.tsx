'use client';
import { useEffect, useState } from 'react';
import { Code2, Loader2 } from 'lucide-react';
import { exchangeSession } from '../../../lib/api';

export default function GithubCallback() {
  const [message, setMessage] = useState('Finishing GitHub sign-in…');

  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    const error = fragment.get('error');
    const token = fragment.get('token');
    // Drop the fragment from the address bar before doing anything else.
    window.history.replaceState(null, '', window.location.pathname);

    if (error) {
      setMessage(`GitHub sign-in failed: ${error} You can close this tab and try again.`);
      return;
    }
    if (!token) {
      setMessage('No sign-in token was returned. Please try again from the dashboard.');
      return;
    }

    exchangeSession(token)
      .then(() => window.location.replace('/'))
      .catch(() => setMessage('Your session could not be verified. Please try signing in again.'));
  }, []);

  return <main className="grid-bg flex min-h-screen items-center justify-center px-5">
    <div className="glass w-full max-w-md rounded-2xl p-6 text-center">
      <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-violet-500/15 text-violet-300 ring-1 ring-violet-400/30"><Code2 size={22}/></div>
      <div className="text-sm font-semibold">CodeLens</div>
      <div className="mt-3 flex items-center justify-center gap-2 text-xs text-slate-400"><Loader2 size={14} className="animate-spin"/> {message}</div>
    </div>
  </main>;
}
