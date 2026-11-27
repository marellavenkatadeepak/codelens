// In Vercel services mode, BACKEND_URL is injected by the binding and contains the internal backend base URL
// For local development, fall back to localhost:8000
const API = process.env.BACKEND_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
export type Finding = { id:string; title:string; severity:string; category:string; line?:number|null; file?:string; description:string; recommendation:string; snippet?:string|null };
export type ReviewResult = { id:number; title:string; score:number; findings:Finding[]; summary:string; counts?:Record<string,number>; files_scanned?:number };
async function request<T>(path:string, options?:RequestInit):Promise<T> {
  // The path already includes /api prefix from the calling functions
  const response = await fetch(`${API}${path}`, { ...options, headers:{'Content-Type':'application/json', ...(options?.headers||{})}, cache:'no-store' });
  if (!response.ok) { let message = `Request failed (${response.status})`; try { const body = await response.json(); message = body.detail || message; } catch {} throw new Error(message); }
  return response.json();
}
export const analyzeCode = (body:{code:string;language:string;title:string;use_ai:boolean}) => request<ReviewResult>('/api/reviews/analyze',{method:'POST',body:JSON.stringify(body)});
export const analyzeGithub = (body:{repository:string;use_ai:boolean}) => request<ReviewResult>('/api/reviews/github',{method:'POST',body:JSON.stringify(body)});
export const getReviews = () => request<any[]>('/api/reviews');
export const getReview = (id:number) => request<ReviewResult>(`/api/reviews/${id}`);
