'use client';

import { useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { createApi, type Api } from '@/lib/api';
import { useConfig } from '@/lib/configContext';
import { GOOGLE_PHOTO_HOST } from '@/lib/csp';
import { clearCurrentJob } from '@/lib/currentJob';
import { clearDrafts, dropDraftsNotOf, hasDrafts } from '@/lib/drafts';

const KEY = 'lp-token';

export interface Auth {
  /** false until sessionStorage has been read (first client render), so the guard never redirects too early. */
  ready: boolean;
  token: string | null;
  user: User | null;
  /** Who is signed in (the Google `sub`), to tell users apart; null when signed out. */
  subject: string | null;
  signIn(idToken: string): void;
  /** The user's own sign-out: asks first when edits are unsaved, then drops them. An expired token takes a different path and keeps them. */
  signOut(): void;
  api: Api;
}
const AuthContext = createContext<Auth | null>(null);

export function useAuth(): Auth {
  const a = useContext(AuthContext);
  if (!a) throw new Error('useAuth must be used inside <AuthProvider>');
  return a;
}

/** Only in-app paths under /workspace are valid return targets (no open redirect). The path is resolved first, so dot
 * segments (`/workspace/../..//host`) cannot leave /workspace, and backslashes and control characters are refused. */
export function safeNext(next: string | null | undefined): string | null {
  if (!next || /[\\\u0000-\u001f\u007f]/.test(next)) return null;
  try {
    const u = new URL(next, 'http://x');
    if (u.origin !== 'http://x' || !/^\/workspace(?:\/|$)/.test(u.pathname)) return null;
    return u.pathname + u.search + u.hash;
  } catch {
    return null;
  }
}


/** The `picture` claim, only when it is an https URL on Google's photo host (no port, no credentials). Anything else is dropped. */
export function safePicture(url: unknown): string | undefined {
  if (typeof url !== 'string') return undefined;
  try {
    const u = new URL(url);
    return u.protocol === 'https:' && u.hostname === GOOGLE_PHOTO_HOST && u.port === '' && !u.username && !u.password ? u.href : undefined;
  } catch {
    return undefined;
  }
}

export interface User { email: string; picture?: string }

function claimsOf(token: string): { email?: unknown; picture?: unknown; sub?: unknown } {
  try {
    const body = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const bytes = Uint8Array.from(atob(body), (c) => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch { return {}; /* not a JWT */ }
}

/** Display only: the server verifies the token. Google ID tokens are JWTs with `email` and `picture` claims; `dev-token` is not. */
export function userOf(token: string): User {
  const claims = claimsOf(token);
  return typeof claims.email === 'string' ? { email: claims.email, picture: safePicture(claims.picture) } : { email: 'dev user' };
}

/** Who a token belongs to: the Google `sub`. A token without one stands for itself, so it can never match another person's. */
export const subjectOf = (token: string): string => {
  const { sub } = claimsOf(token);
  return typeof sub === 'string' && sub ? sub : token;
};

const store = {
  get: () => { try { return sessionStorage.getItem(KEY); } catch { return null; } },
  set: (t: string | null) => {
    try { t ? sessionStorage.setItem(KEY, t) : sessionStorage.removeItem(KEY); } catch { /* storage blocked: memory only */ }
  },
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const config = useConfig();
  const queryClient = useQueryClient();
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

  // Nothing the last session loaded may be seen by the next one in this tab.
  const forget = useCallback(() => {
    queryClient.clear();
    clearCurrentJob();
  }, [queryClient]);
  const signIn = useCallback((t: string) => {
    const subject = subjectOf(t);
    dropDraftsNotOf(subject); // another person's unsaved edits are not handed on
    if (tokenRef.current && subjectOf(tokenRef.current) !== subject) forget();
    set(t);
  }, [set, forget]);
  const signOut = useCallback(() => {
    if (hasDrafts() && !window.confirm('You have edits that are not saved. If you sign out, they are lost. Sign out anyway?')) return;
    clearDrafts();
    forget();
    set(null);
  }, [set, forget]);
  // A 401 means the token expired: clear it. The workspace guard then sends the user to login with the current path as `next`.
  // Unsaved edits stay in memory, so the same user finds them after signing in again.
  const expire = useCallback(() => {
    forget();
    set(null);
  }, [set, forget]);
  const api = useMemo(
    () => createApi({ apiBase: config?.apiBase ?? '' }, () => tokenRef.current, expire),
    [config?.apiBase, expire],
  );

  // Edits live only in this page's memory: leaving (reload, closing the tab) would lose them.
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (hasDrafts()) e.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, []);

  const value = useMemo<Auth>(
    () => ({ ready, token, user: token ? userOf(token) : null, subject: token ? subjectOf(token) : null, signIn, signOut, api }),
    [ready, token, signIn, signOut, api],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
