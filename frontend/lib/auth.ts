export type AuthUser = {
  id: number;
  email: string;
  username: string;
  github_login?: string | null;
  created_at: string;
};

const CSRF_COOKIE = 'codelens_csrf';

/** Read the non-httpOnly CSRF token issued alongside the session cookie. */
export function getCsrfToken(): string | null {
  if (typeof document === 'undefined') return null;
  const entry = document.cookie.split('; ').find((row) => row.startsWith(`${CSRF_COOKIE}=`));
  return entry ? decodeURIComponent(entry.slice(CSRF_COOKIE.length + 1)) : null;
}
