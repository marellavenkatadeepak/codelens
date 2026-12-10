'use client';
import { useEffect, useState } from 'react';
import { Code2, Loader2 } from 'lucide-react';
import { exchangeSession } from '../../../lib/api';

export default function GithubCallback() {
  const [message, setMessage] = useState('Finishing GitHub sign-in…');
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    const error = fragment.get('error');
    const token = fragment.get('token');
    // Drop the fragment from the address bar before doing anything else.
    window.history.replaceState(null, '', window.location.pathname);

    if (error) {
      setFailed(true);
      setMessage(`GitHub sign-in failed: ${error} You can close this tab and try again.`);
      return;
    }
    if (!token) {
      setFailed(true);
      setMessage('No sign-in token was returned. Please try again from the dashboard.');
      return;
    }

    exchangeSession(token)
      .then(() => window.location.replace('/'))
      .catch(() => {
        setFailed(true);
        setMessage('Your session could not be verified. Please try signing in again.');
      });
  }, []);

  return (
    <main className="cl-auth">
      <div className="cl-auth-frame">
        <div className="cl-auth-brand">
          <span className="cl-mark">
            <Code2 size={18} />
          </span>
          <div>
            <div className="cl-wordmark">CodeLens</div>
            <div className="cl-hint">Code review</div>
          </div>
        </div>

        <div className="cl-auth-copy">
          <h1>Connecting GitHub</h1>
          <p>We verify your GitHub account, then return you to the workspace automatically.</p>
        </div>

        <div className={`cl-inline-status${failed ? ' cl-error-text' : ''}`} role="status" aria-live="polite">
          {!failed && <Loader2 size={14} className="spin" aria-hidden="true" />}
          <span>{message}</span>
        </div>
      </div>
    </main>
  );
}
