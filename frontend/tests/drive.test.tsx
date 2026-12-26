import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => '/workspace/settings/',
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

import Settings from '@/app/workspace/settings/page';
import { json, renderPage, signIn, stubCore } from './stubCore';

const GOOGLE = 'https://accounts.google.com/o/oauth2/v2/auth?client_id=x&state=S1';
const assign = vi.fn();

/** jsdom's location cannot be wrapped in a Proxy (its methods are unforgeable), so stand in with the parts the page reads, live. */
function stubAssign() {
  const real = window.location;
  vi.stubGlobal('location', {
    assign,
    get search() { return real.search; },
    get pathname() { return real.pathname; },
    get href() { return real.href; },
    get origin() { return real.origin; },
  });
}

/** Fake core for the Drive routes. `settings` is what GET /me/settings answers (and changes after a callback or disconnect). */
function drive(opts: { settings?: Record<string, unknown>; callback?: Response; connect?: Response } = {}) {
  const settings: Record<string, unknown> = { keep_history: true, drive_connected: false, ...opts.settings };
  const calls = stubCore(
    ({ method, path }) => {
      if (path === '/me/settings' && method === 'GET') return json({ ...settings }); // a snapshot, as a real response would be
      if (path === '/me/drive/connect') return opts.connect ?? json({ authorize_url: GOOGLE });
      if (path === '/me/drive/callback') {
        if (opts.callback) return opts.callback;
        Object.assign(settings, { drive_connected: true, drive_reconnect_needed: undefined });
        return json({ drive_connected: true });
      }
      if (path === '/me/drive/disconnect') {
        Object.assign(settings, { drive_connected: false });
        return json({ drive_connected: false, deleted_jobs: 3 });
      }
    },
    { drive: true },
  );
  return calls;
}
const at = (search: string) => window.history.pushState({}, '', `/workspace/settings/${search}`);

// Drive is Planned unless the build sets NEXT_PUBLIC_DRIVE=1 (lib/config.ts); these tests cover the switched-on screen.
beforeEach(() => {
  vi.stubEnv('NEXT_PUBLIC_DRIVE', '1');
  signIn();
  assign.mockReset();
  at('');
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe('Google Drive connect', () => {
  it('sends the browser to the Google address the core returns', async () => {
    const calls = drive();
    stubAssign();
    renderPage(<Settings />);
    fireEvent.click(await screen.findByRole('button', { name: 'Connect Google Drive' }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith(GOOGLE));
    expect(calls.filter((c) => c.path === '/me/drive/connect')).toHaveLength(1);
  });

  it('refuses to navigate anywhere but accounts.google.com', async () => {
    for (const url of ['https://evil.test/auth', 'http://accounts.google.com/o', 'https://accounts.google.com.evil.test/o', 'javascript:alert(1)']) {
      drive({ connect: json({ authorize_url: url }) });
      stubAssign();
      renderPage(<Settings />);
      fireEvent.click(await screen.findByRole('button', { name: 'Connect Google Drive' }));
      expect((await screen.findByRole('alert')).textContent).toMatch(/could not be connected/);
      expect(assign).not.toHaveBeenCalled();
      cleanup();
    }
  });

  it('returning from Google: sends code and state, cleans the address, refetches and confirms', async () => {
    const calls = drive();
    at('?code=CODE-123&state=STATE-456');
    renderPage(<Settings />);
    await waitFor(() => expect(calls.find((c) => c.path === '/me/drive/callback')).toBeTruthy());
    expect(calls.find((c) => c.path === '/me/drive/callback')).toMatchObject({ method: 'POST', body: { code: 'CODE-123', state: 'STATE-456' } });
    expect(window.location.search).toBe('');
    expect((await screen.findByText(/Google Drive is connected/)).closest('[role=status]')).toBeTruthy();
    expect(await screen.findByRole('button', { name: 'Disconnect Google Drive' })).toBeTruthy();
    expect(calls.filter((c) => c.path === '/me/settings' && c.method === 'GET').length).toBeGreaterThan(1);
    expect(document.body.textContent).not.toMatch(/CODE-123|STATE-456/);
    expect(calls.filter((c) => c.path === '/me/drive/callback')).toHaveLength(1);
  });

  it('error=access_denied says it was cancelled and sends nothing', async () => {
    const calls = drive();
    at('?error=access_denied&state=STATE-456');
    renderPage(<Settings />);
    expect((await screen.findByText(/Drive connection was cancelled/)).textContent).toBeTruthy();
    expect(calls.some((c) => c.path === '/me/drive/callback')).toBe(false);
    expect(window.location.search).toBe('');
    expect(screen.getByRole('button', { name: 'Connect Google Drive' })).toBeTruthy();
  });

  it('a rejected callback shows the message and Try again starts over', async () => {
    const calls = drive({ callback: json({ code: 'invalid_state', message: 'This connection link has expired. Connect again.' }, 400) });
    stubAssign();
    at('?code=C&state=S');
    renderPage(<Settings />);
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toMatch(/This connection link has expired/);
    expect(window.location.search).toBe('');
    fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith(GOOGLE));
    expect(calls.filter((c) => c.path === '/me/drive/connect')).toHaveLength(1);
  });

  it('offers Reconnect Drive when the core says the connection stopped working', async () => {
    drive({ settings: { drive_connected: false, drive_reconnect_needed: true } });
    stubAssign();
    renderPage(<Settings />);
    expect(await screen.findByText(/stopped working/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Connect Google Drive' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Reconnect Drive' }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith(GOOGLE));
  });

  it('does not use code and state when the service has no Drive', async () => {
    const calls = stubCore(({ path }) => (path === '/me/settings' ? json({ keep_history: true }) : undefined));
    at('?code=C&state=S');
    renderPage(<Settings />);
    await screen.findByRole('switch', { name: /Keep history/ });
    expect(calls.some((c) => c.path === '/me/drive/callback')).toBe(false);
  });
});

describe('Google Drive disconnect', () => {
  it('disconnects without deleting anything by default', async () => {
    const calls = drive({ settings: { drive_connected: true } });
    renderPage(<Settings />);
    fireEvent.click(await screen.findByRole('button', { name: 'Disconnect Google Drive' }));
    await waitFor(() => expect(calls.find((c) => c.path === '/me/drive/disconnect')).toBeTruthy());
    expect(calls.find((c) => c.path === '/me/drive/disconnect')).toMatchObject({ method: 'POST', body: { delete_server_copies: false } });
    expect(await screen.findByRole('button', { name: 'Connect Google Drive' })).toBeTruthy();
  });

  it('also deleting the files here needs the checkbox and a confirmation', async () => {
    const calls = drive({ settings: { drive_connected: true } });
    renderPage(<Settings />);
    fireEvent.click(await screen.findByRole('checkbox', { name: /also delete my files from this service/i }));
    fireEvent.click(screen.getByRole('button', { name: 'Disconnect Google Drive' }));
    const ask = await screen.findByRole('alertdialog');
    expect(ask.textContent).toMatch(/cannot be recovered/);
    expect(calls.some((c) => c.path === '/me/drive/disconnect')).toBe(false);
    fireEvent.click(within(ask).getByRole('button', { name: 'Disconnect and delete my files' }));
    await waitFor(() => expect(calls.find((c) => c.path === '/me/drive/disconnect')?.body).toEqual({ delete_server_copies: true }));
    expect((await screen.findByText(/3 jobs were deleted/)).textContent).toMatch(/Drive stay/);
  });
});
