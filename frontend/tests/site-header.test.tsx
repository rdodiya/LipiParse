import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const nav = vi.hoisted(() => ({ path: '/' }));
vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => nav.path,
  useSearchParams: () => new URLSearchParams(''),
}));

import Providers from '@/app/providers';
import SiteHeader from '@/components/SiteHeader';

const json = (body: unknown) => ({ ok: true, status: 200, json: async () => body }) as Response;

// A JWT-shaped token: only the payload is read, and only for display.
const jwt = (claims: object) => `h.${btoa(JSON.stringify(claims)).replace(/=+$/, '')}.s`;

const app = () => render(<Providers><SiteHeader /></Providers>);

beforeEach(() => {
  // jsdom has no <dialog> methods.
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); this.dispatchEvent(new Event('close')); };
  sessionStorage.clear();
  nav.path = '/';
  vi.stubGlobal('fetch', vi.fn(async () => json({ apiBase: 'http://api.test' })));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('site header on public pages', () => {
  it('signed out: offers Sign in', () => {
    app();
    expect(screen.getAllByRole('link', { name: 'Sign in' }).length).toBeGreaterThan(0);
    expect(screen.getByRole('link', { name: 'Upload a file' })).toBeTruthy();
  });

  it('signed in: shows the email and a photo, links to the workspace, and no Sign in', async () => {
    sessionStorage.setItem('lp-token', jwt({ email: 'asha@example.com', picture: 'https://lh3.googleusercontent.com/a/x' }));
    app();
    const me = await screen.findByRole('link', { name: /asha@example\.com/ });
    expect(me.getAttribute('href')).toMatch(/^\/workspace\/?$/);
    expect(me.textContent).toContain('asha@example.com');
    expect(me.querySelector('img')?.getAttribute('src')).toBe('https://lh3.googleusercontent.com/a/x');
    expect(screen.queryByRole('link', { name: 'Sign in' })).toBeNull();
    expect(screen.queryByRole('link', { name: 'Upload a file' })).toBeNull();
  });

  it('signed in without a photo: falls back to the initial', async () => {
    sessionStorage.setItem('lp-token', jwt({ email: 'asha@example.com' }));
    app();
    const me = await screen.findByRole('link', { name: /asha@example\.com/ });
    expect(me.querySelector('img')).toBeNull();
    expect(me.textContent).toContain('A');
  });

  it('content pages get the same header', async () => {
    nav.path = '/privacy/';
    sessionStorage.setItem('lp-token', jwt({ email: 'asha@example.com' }));
    app();
    expect(await screen.findByRole('link', { name: /asha@example\.com/ })).toBeTruthy();
  });

  it('the menu on a public page shows the account and Sign out, not Sign in', async () => {
    sessionStorage.setItem('lp-token', jwt({ email: 'asha@example.com' }));
    app();
    await screen.findByRole('link', { name: /asha@example\.com/ });
    screen.getByRole('button', { name: 'Open menu' }).click();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign out', hidden: true })).toBeTruthy());
    expect(screen.queryByRole('link', { name: 'Sign in', hidden: true })).toBeNull();
    expect(screen.queryByRole('link', { name: 'Upload a file', hidden: true })).toBeNull();
  });
});
