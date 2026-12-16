export type UserRole = 'HOD_ADMIN' | 'COORDINATOR' | 'FACULTY' | 'PROCTOR';

const ROLE_STORAGE_KEY = 'tt_user_role';

export function getStoredRole(): UserRole {
  if (typeof window === 'undefined') return 'HOD_ADMIN';
  const r = window.localStorage.getItem(ROLE_STORAGE_KEY);
  if (r === 'HOD_ADMIN' || r === 'COORDINATOR' || r === 'FACULTY' || r === 'PROCTOR') {
    return r;
  }
  return 'HOD_ADMIN';
}

export function setStoredRole(role: UserRole): void {
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(ROLE_STORAGE_KEY, role);
  }
}

export async function apiFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const role = getStoredRole();
  const headers = new Headers(options.headers || {});
  headers.set('X-User-Role', role);
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`/api${path}`, {
    ...options,
    headers,
    cache: 'no-store',
  });

  if (!res.ok) {
    let errBody: any = null;
    try {
      errBody = await res.json();
    } catch {
      errBody = await res.text();
    }
    const detail = errBody?.detail;
    const msg =
      typeof detail === 'string'
        ? detail
        : detail?.message || (detail?.reasons ? detail.reasons.join(' | ') : JSON.stringify(errBody));
    const err = new Error(msg || `HTTP ${res.status}`);
    (err as any).detail = detail;
    (err as any).status = res.status;
    throw err;
  }

  const ct = res.headers.get('content-type') || '';
  if (ct.includes('application/json')) {
    return res.json();
  }
  return res.text() as unknown as T;
}
