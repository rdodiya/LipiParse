import { cleanup, fireEvent, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => '/workspace/plans/',
  useSearchParams: () => new URLSearchParams(),
}));

import Workspace from '@/app/workspace/page';
import Plans from '@/app/workspace/plans/page';
import { json, renderPage, signIn, stubCore } from './stubCore';

beforeEach(signIn);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('plans screen', () => {
  const core = (config: Record<string, unknown>, left: unknown = { trial_pages_left: 17 }) =>
    stubCore(({ url }) => (url.pathname === '/me/plan' ? json(left) : undefined), config);

  it('plans page renders prices from config, not constants', async () => {
    // Odd numbers on purpose: if the page held its own prices these could not appear.
    core({ plans: { currency: 'INR', packs: [{ id: 'a', pages: 650, price: 777 }, { id: 'b', pages: 1300, price: 1425 }], annual: { price: 12345 } } });
    renderPage(<Plans />);
    const packs = await screen.findByRole('table', { name: 'Page packs' });
    expect(within(packs).getByRole('row', { name: /650/ }).textContent).toMatch(/777/);
    expect(within(packs).getByRole('row', { name: /1,300/ }).textContent).toMatch(/1,425/);
    expect(screen.getByText(/12,345/)).toBeTruthy(); // the annual plan, in Indian grouping
    expect((await screen.findByText(/Trial pages left/)).textContent).toMatch(/17/);
  });

  it('says plans are not available yet when the service has none, and still shows the trial', async () => {
    core({});
    renderPage(<Plans />);
    expect((await screen.findByText(/not available yet/)).textContent).toMatch(/Plans/);
    expect(screen.queryByRole('table')).toBeNull();
    expect((await screen.findByText(/Trial pages left/)).textContent).toMatch(/17/);
  });
});

describe('trial_exhausted', () => {
  it('trial_exhausted error links to /workspace/plans', async () => {
    stubCore(({ method, url }) => {
      if (url.pathname === '/jobs' && method === 'POST') return json({ code: 'trial_exhausted', message: 'Your free trial pages are used up.', retryable: false }, 402);
      if (url.pathname === '/jobs' || url.pathname === '/parties') return json([]);
    });
    renderPage(<Workspace />);
    await screen.findByText('Drop a PDF, image or Word file here');
    const input = document.querySelector('input[type=file]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(['%PDF-1.4 x'], 'april.pdf', { type: 'application/pdf' })] } });
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toMatch(/trial pages are used up/);
    expect(within(alert).getByRole('link', { name: /plans/i }).getAttribute('href')).toMatch(/\/workspace\/plans\/?$/);
  });
});
