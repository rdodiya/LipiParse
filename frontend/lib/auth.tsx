'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { createApi, type Api } from '@/lib/api';
import { useConfig } from '@/lib/configContext';

const KEY = 'lp-token';

export interface Auth {
  /** false until sessionStorage has been read (first client render), so the guard never redirects too early. */
  ready: boolean;
  token: string | null;
  user: { email: string } | null;
  signIn(idToken: string): void;
  signOut(): void;
  api: Api;
}
const AuthContext = createContext<Auth | null>(null);

export function useAuth(): Auth {
  const a = useContext(AuthContext);
  if (!a) throw new Error('useAuth must be used inside <AuthProvider>');
  return a;
}

/** Only in-app paths under /workspace are valid return targets (no open redirect). */
export function safeNext(next: string | null | undefined): string | null {
  return next && /^\/workspace(?:[/?#]|$)/.test(next) ? next : null;
}

// Display only: the server verifies the token. Google ID tokens are JWTs with an `email` claim; `dev-token` is not.
function emailOf(token: string): string {
  try {
    const body = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const email = (JSON.parse(atob(body)) as { email?: unknown }).email;
    if (typeof email === 'string') return email;
  } catch { /* not a JWT */ }
  return 'dev user';
}

const store = {
  get: () => { try { return sessionStorage.getItem(KEY); } catch { return null; } },
  set: (t: string | null) => {
    try { t ? sessionStorage.setItem(KEY, t) : sessionStorage.removeItem(KEY); } catch { /* storage blocked: memory only */ }
  },
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const config = useConfig();
  const [token, setToken] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const tokenRef = useRef<string | null>(null); // api reads the latest token synchronously

  const set = useCallback((t: string | null) => {
    tokenRef.current = t;
    store.set(t);
    setToken(t);
  }, []);
  useEffect(() => {
    set(store.get());
    setReady(true);
  }, [set]);

  const signOut = useCallback(() => set(null), [set]);
  // A 401 means the token expired: clear it. The workspace guard then sends the user to login with the current path as `next`.
  const api = useMemo(
    () => createApi({ apiBase: config?.apiBase ?? '' }, () => tokenRef.current, signOut),
    [config?.apiBase, signOut],
  );

  const value = useMemo<Auth>(
    () => ({ ready, token, user: token ? { email: emailOf(token) } : null, signIn: set, signOut, api }),
    [ready, token, set, signOut, api],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
