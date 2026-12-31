import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => '/workspace/',
  useSearchParams: () => new URLSearchParams(),
}));

import Workspace from '@/app/workspace/page';
import Usage from '@/components/Usage';
import { json, renderPage, signIn, stubCore } from './stubCore';

beforeEach(signIn);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('usage after an upload', () => {
  it('asks for the plan again once the upload has started', async () => {
    let scans = 8;
    const calls = stubCore(({ method, url }) => {
      if (url.pathname === '/me/plan') return json({ scans_used: scans });
      if (url.pathname === '/jobs' && method === 'POST') { scans = 9; return json({ id: '5', status: 'queued', name: 'april.pdf' }); }
      if (url.pathname === '/jobs/5') return json({ id: '5', status: 'running', name: 'april.pdf' });
      if (url.pathname === '/jobs' || url.pathname === '/parties') return json([]);
    });
    renderPage(<><Usage /><Workspace /></>);
    expect((await screen.findByText('Scans used')).nextElementSibling!.textContent).toBe('8');

    const input = document.querySelector('input[type=file]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(['%PDF-1.4 x'], 'april.pdf', { type: 'application/pdf' })] } });

    await waitFor(() => expect(screen.getByText('Scans used').nextElementSibling!.textContent).toBe('9'));
    expect(calls.filter((c) => c.path === '/me/plan').length).toBeGreaterThanOrEqual(2);
  });
});
