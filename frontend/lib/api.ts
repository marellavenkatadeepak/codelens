import { getCsrfToken, type AuthUser } from './auth';

// Browser requests stay on the dashboard origin and are proxied to the API.
// The public API base is only needed for the GitHub OAuth redirect.
const API = '';
const API_ABS = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export type { AuthUser };
export type Finding = { id:string; title:string; severity:string; category:string; line?:number|null; file?:string; position?:number; description:string; recommendation:string; snippet?:string|null };
export type DiffFile = { path:string; language:string; status:string; additions:number; deletions:number; patch:string; line_map:Record<string,number>; findings:Finding[] };
export type PullRequest = { number:number; title:string; repository:string; url:string; head_sha:string; base_ref:string; head_ref:string };
export type ReviewResult = { id:number; title:string; score:number; findings:Finding[]; summary:string; counts?:Record<string,number>; files_scanned?:number; pull_request?:PullRequest; diff_files?:DiffFile[]; posted_comments?:{posted:number; error?:string} };
export type Job = { id:string; kind:string; status:'queued'|'running'|'completed'|'failed'; payload:Record<string,unknown>; result:ReviewResult|null; review_id:number|null; error:string|null; created_at:string; updated_at:string };
export type AuthResponse = { access_token:string; token_type:string; user:AuthUser };
export type GitHubRepo = { id:number; full_name:string; name:string; private:boolean; language:string|null; description:string };

async function request<T>(path:string, options?:RequestInit):Promise<T> {
  const headers: Record<string,string> = { 'Content-Type':'application/json', ...(options?.headers as Record<string,string> || {}) };
  const method = (options?.method || 'GET').toUpperCase();
  if (!['GET','HEAD','OPTIONS'].includes(method)) {
    const csrf = getCsrfToken();
    if (csrf) headers['X-CSRF-Token'] = csrf;
  }
  const response = await fetch(`${API}${path}`, { ...options, headers, cache:'no-store', credentials:'include' });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try { const body = await response.json(); message = body.detail || message; } catch {}
    throw new Error(message);
  }
  return response.json();
}

export const register = (body:{email:string;username:string;password:string}) =>
  request<AuthResponse>('/api/auth/register', { method:'POST', body:JSON.stringify(body) });

export const login = (body:{email:string;password:string}) =>
  request<AuthResponse>('/api/auth/login', { method:'POST', body:JSON.stringify(body) });

export const me = () => request<AuthUser>('/api/auth/me');

export const githubAuthUrl = (link = false) =>
  request<{ url:string }>(`/api/auth/github/${link ? 'link' : 'start'}`);

/** Open GitHub sign-in as a top-level navigation so the OAuth state cookie is first-party. */
export function startGithubSignIn(): void {
  window.location.href = `${API_ABS}/api/auth/github/start?redirect=1`;
}

export const exchangeSession = (accessToken: string) =>
  request<AuthUser>('/api/auth/session', { method:'POST', body: JSON.stringify({ access_token: accessToken }) });

export const logout = () => request<{ ok: boolean }>('/api/auth/logout', { method:'POST' });

export const getGithubRepos = () => request<GitHubRepo[]>('/api/github/repos');

export const analyzeCode = (body:{code:string;language:string;title:string;use_ai:boolean}) =>
  request<ReviewResult>('/api/reviews/analyze',{method:'POST',body:JSON.stringify(body)});

export const analyzeGithub = (body:{repository:string;use_ai:boolean}) =>
  request<ReviewResult>('/api/reviews/github',{method:'POST',body:JSON.stringify(body)});

export const analyzePullRequest = (body:{repository:string;pull_number:number;use_ai:boolean;post_comments:boolean}) =>
  request<ReviewResult>('/api/reviews/pull-request',{method:'POST',body:JSON.stringify(body)});

export const queueGithubJob = (body:{repository:string;use_ai:boolean}) =>
  request<Job>('/api/jobs/github',{method:'POST',body:JSON.stringify(body)});

export const queuePullRequestJob = (body:{repository:string;pull_number:number;use_ai:boolean;post_comments:boolean}) =>
  request<Job>('/api/jobs/pull-request',{method:'POST',body:JSON.stringify(body)});

export const getJob = (id:string) => request<Job>(`/api/jobs/${id}`);
export const getJobs = () => request<Job[]>('/api/jobs');

export const getReviews = () => request<any[]>('/api/reviews');
export const getReview = (id:number) => request<ReviewResult>(`/api/reviews/${id}`);
