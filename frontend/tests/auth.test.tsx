import { QueryClient, useQueryClient } from '@tanstack/react-query';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// next/navigation needs the app router; fake just what the app uses.
const nav = vi.hoisted(() => ({ replace: vi.fn(), path: '/workspace/', search: '' }));
vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: nav.replace, push: nav.replace }),
  usePathname: () => nav.path,
  useSearchParams: () => new URLSearchParams(nav.search),
}));

import Landing from '@/app/page';
import LoginPage from '@/app/login/page';
import Providers from '@/app/providers';
import WorkspaceLayout from '@/app/workspace/layout';
import { useAuth } from '@/lib/auth';
import { clearDrafts, getDraft, hasDrafts, keepDraft } from '@/lib/drafts';

const publicConfig = {
  brand: { name: 'LipiParse' },
  devLogin: true,
  documentTypes: [],
  limits: { maxPages: 3, maxFileMb: 10 },
  screens: [],
};
const json = (body: unknown, status = 200) =>
  ({ ok: status < 400, status, json: async () => body }) as Response;

/** Fake network: config loads (unless `down`), GET /jobs answers `jobsStatus`. */
function stubNetwork({ down = false, jobsStatus = 200, extra = {} as Record<string, unknown> } = {}) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url.endsWith('/config.json')) return json({ apiBase: 'http://api.test' });
      if (down) throw new TypeError('Failed to fetch');
      if (url.endsWith('/public-config')) return json({ ...publicConfig, ...extra });
      if (url.endsWith('/jobs')) return json(jobsStatus === 200 ? [] : { code: 'unauthorized' }, jobsStatus);
      return json({}, 404);
    }),
  );
}

const at = (path: string, search = '') => {
  nav.path = path;
  nav.search = search;
  window.history.pushState({}, '', path + search);
};
const app = (ui: ReactNode) => render(<Providers>{ui}</Providers>);

beforeEach(() => {
  sessionStorage.clear();
  nav.replace.mockClear();
  at('/workspace/');
  stubNetwork();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('workspace guard', () => {
  it('workspace layout redirects to /login with next param when no token', async () => {
    at('/workspace/job/', '?id=7');
    app(<WorkspaceLayout>secret</WorkspaceLayout>);
    await waitFor(() =>
      expect(nav.replace).toHaveBeenCalledWith('/login?next=' + encodeURIComponent('/workspace/job/?id=7')),
    );
    expect(screen.queryByText('secret')).toBeNull();
  });

  it('shows the workspace when a token is stored', async () => {
    sessionStorage.setItem('lp-token', 'dev-token');
    app(<WorkspaceLayout>secret</WorkspaceLayout>);
    expect(await screen.findByText('secret')).toBeTruthy();
    expect(nav.replace).not.toHaveBeenCalled();
  });

  it('shows the service-unreachable screen inside the workspace when config fails', async () => {
    stubNetwork({ down: true });
    sessionStorage.setItem('lp-token', 'dev-token');
    app(<WorkspaceLayout>secret</WorkspaceLayout>);
    expect(await screen.findByRole('button', { name: 'Retry' })).toBeTruthy();
    expect(screen.queryByText('secret')).toBeNull();
  });

  it('a 401 from the API clears the token and redirects to login with next', async () => {
    stubNetwork({ jobsStatus: 401 });
    sessionStorage.setItem('lp-token', 'expired');
    at('/workspace/job/', '?id=7');
    function Probe() {
      const { api } = useAuth();
      return <button onClick={() => void api.get('/jobs').catch(() => {})}>load</button>;
    }
    app(
      <WorkspaceLayout>
        <Probe />
      </WorkspaceLayout>,
    );
    fireEvent.click(await screen.findByRole('button', { name: 'load' }));
    await waitFor(() =>
      expect(nav.replace).toHaveBeenCalledWith('/login?next=' + encodeURIComponent('/workspace/job/?id=7')),
    );
    expect(sessionStorage.getItem('lp-token')).toBeNull();
  });
});

const jwt = (claims: object) => `h.${btoa(JSON.stringify(claims))}.s`;
const ROWS = [{ a: 1 }];

describe('ending a session', () => {
  let qc: QueryClient;
  let auth: ReturnType<typeof useAuth>;
  function Probe() {
    qc = useQueryClient();
    auth = useAuth();
    return null;
  }
  const signedIn = async (token = 'dev-token') => {
    sessionStorage.setItem('lp-token', token);
    sessionStorage.setItem('lp-current-job', '7');
    app(<Probe />);
    await waitFor(() => expect(auth.token).toBe(token));
    qc.setQueryData(['jobs'], [{ id: '7' }]);
  };
  afterEach(clearDrafts);

  it('signing out clears the query cache, the current job and the token', async () => {
    await signedIn();
    act(() => auth.signOut());
    expect(qc.getQueryData(['jobs'])).toBeUndefined();
    expect(sessionStorage.getItem('lp-current-job')).toBeNull();
    expect(sessionStorage.getItem('lp-token')).toBeNull();
  });

  it('a 401 clears the query cache and the current job too', async () => {
    stubNetwork({ jobsStatus: 401 });
    await signedIn('expired');
    await act(async () => void (await auth.api.get('/jobs').catch(() => {})));
    expect(auth.token).toBeNull();
    expect(qc.getQueryData(['jobs'])).toBeUndefined();
    expect(sessionStorage.getItem('lp-current-job')).toBeNull();
  });

  it('a late 401 for an old token does not sign out the newer session', async () => {
    let answer: (r: Response) => void = () => {};
    vi.stubGlobal('fetch', vi.fn((url: string) => (url.endsWith('/config.json') ? Promise.resolve(json({ apiBase: 'http://api.test' })) : new Promise<Response>((r) => (answer = r)))));
    await signedIn('old');
    const slow = auth.api.get('/jobs').catch(() => {});
    act(() => auth.signIn('new'));
    answer(json({ code: 'unauthorized' }, 401));
    await act(async () => void (await slow));
    expect(auth.token).toBe('new');
  });

  it('a 401 keeps unsaved edits, a sign-out discards them after asking', async () => {
    stubNetwork({ jobsStatus: 401 });
    await signedIn('expired');
    keepDraft('dev-token', '7', 1, ROWS);
    await act(async () => void (await auth.api.get('/jobs').catch(() => {})));
    expect(auth.token).toBeNull();
    expect(getDraft('dev-token', '7')).toBeTruthy();

    act(() => auth.signIn('dev-token'));
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true);
    act(() => auth.signOut());
    expect(auth.token).toBe('dev-token'); // declined: nothing happens
    expect(getDraft('dev-token', '7')).toBeTruthy();
    act(() => auth.signOut());
    expect(confirm).toHaveBeenCalledTimes(2);
    expect(auth.token).toBeNull();
    expect(getDraft('dev-token', '7')).toBeUndefined();
  });

  it('does not ask when there is nothing unsaved', async () => {
    await signedIn();
    const confirm = vi.spyOn(window, 'confirm');
    act(() => auth.signOut());
    expect(confirm).not.toHaveBeenCalled();
  });

  it('edits come back for the same Google account only; another account drops them', async () => {
    await signedIn(jwt({ sub: 'u1', email: 'a@b.org' }));
    keepDraft('u1', '7', 1, ROWS);
    act(() => auth.signIn(jwt({ sub: 'u1', email: 'a@b.org' })));
    expect(getDraft('u1', '7')).toBeTruthy();
    act(() => auth.signIn(jwt({ sub: 'u2', email: 'c@d.org' })));
    expect(getDraft('u1', '7')).toBeUndefined();
    expect(hasDrafts()).toBe(false);
  });

  it('warns before the page is left while edits are unsaved, and only then', async () => {
    await signedIn();
    const leave = () => {
      const e = new Event('beforeunload', { cancelable: true });
      window.dispatchEvent(e);
      return e.defaultPrevented;
    };
    expect(leave()).toBe(false);
    keepDraft('dev-token', '7', 1, ROWS);
    expect(leave()).toBe(true);
  });
});

describe('login page', () => {
  it('after sign-in returns to the next path', async () => {
    at('/login/', '?next=' + encodeURIComponent('/workspace/job/?id=7'));
    app(<LoginPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Continue as dev user' }));
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith('/workspace/job/?id=7'));
    expect(sessionStorage.getItem('lp-token')).toBe('dev-token');
  });

  it('says so when unsaved edits are waiting for the same account', async () => {
    app(<LoginPage />);
    await screen.findByRole('button', { name: 'Continue as dev user' });
    expect(screen.queryByText(/edits that are not saved/)).toBeNull();
    cleanup();
    keepDraft('dev-token', '7', 1, ROWS);
    app(<LoginPage />);
    expect(await screen.findByText(/edits that are not saved/)).toBeTruthy();
    clearDrafts();
  });

  it('ignores a next param that is not under /workspace', async () => {
    at('/login/', '?next=' + encodeURIComponent('https://evil.example/'));
    app(<LoginPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Continue as dev user' }));
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith('/workspace/'));
    expect(nav.replace).not.toHaveBeenCalledWith(expect.stringContaining('evil'));
  });

  it('renders and says so when the service is unreachable', async () => {
    stubNetwork({ down: true });
    app(<LoginPage />);
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeTruthy();
    expect(await screen.findByRole('button', { name: 'Retry' })).toBeTruthy();
  });

  it('states trial numbers only when the service reports them', async () => {
    app(<LoginPage />);
    await screen.findByRole('button', { name: 'Continue as dev user' });
    expect(document.body.textContent).not.toMatch(/scans?|trial/i); // no invented claim
    cleanup();
    stubNetwork({ extra: { trial: { scans: 10, pages: 5 } } });
    app(<LoginPage />);
    expect(await screen.findByText('The free trial includes 10 scans of up to 5 pages each.')).toBeTruthy();
  });

  it('landing page makes no trial claim of its own', () => {
    app(<Landing />);
    expect(document.body.textContent).not.toMatch(/\d+ scans?|pages each/i);
  });

  it('does not load Google Identity Services without a googleClientId', async () => {
    app(<LoginPage />);
    await screen.findByRole('button', { name: 'Continue as dev user' });
    expect(document.querySelector('script[src*="accounts.google.com"]')).toBeNull();
  });
});

describe('public pages', () => {
  it('landing and privacy pages render without a token', () => {
    app(<Landing />);
    expect(screen.getByRole('heading', { level: 1 })).toBeTruthy();
    expect(nav.replace).not.toHaveBeenCalled();
  });

  it('public pages still render when the API is unreachable', async () => {
    stubNetwork({ down: true });
    app(<Landing />);
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(screen.getByRole('heading', { level: 1 })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Retry' })).toBeNull();
  });
});
