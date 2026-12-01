export type AuthUser = {
  id: number;
  email: string;
  username: string;
  github_login?: string | null;
  created_at: string;
};

const TOKEN_KEY = 'codelens_token';

export function getToken(): string | null {
  if (typeof window === 'undefined') return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  if (typeof window === 'undefined') return;
  window.localStorage.removeItem(TOKEN_KEY);
}
