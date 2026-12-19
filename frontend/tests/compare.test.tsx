import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => '/workspace/compare/',
  useSearchParams: () => new URLSearchParams(),
}));

import Compare from '@/app/workspace/compare/page';
import { json, renderPage, signIn, stubCore } from './stubCore';

const JOBS = [
  { id: '1', name: 'our-ledger.pdf', status: 'done', created_at: '2026-12-19T10:00:00Z' },
  { id: '2', name: 'their-ledger.pdf', status: 'done', created_at: '2026-12-18T10:00:00Z' },
  { id: '3', name: 'still-reading.pdf', status: 'running', created_at: '2026-12-18T09:00:00Z' },
];
const FIXTURE = {
  matched: [{ date: '02 Apr', narration: 'UPI / Sharma Traders', amount: 12000 }, { date: '03 Apr', narration: 'NEFT / Patel & Co', amount: 213530 }],
  only_in_1: [{ date: '08 Apr', narration: 'GST payment', amount: 9450 }],
  only_in_2: [],
  amount_differs: [{ date: '15 Apr', narration: 'NEFT / Shah Brothers', amount_1: 60000, amount_2: 6000 }],
};

const core = (response: Record<string, unknown>) =>
  stubCore(({ method, url }) => {
    if (url.pathname === '/jobs' && method === 'GET') return json(JOBS);
    if (url.pathname === '/compare' && method === 'POST') return json(response);
  });

async function runCompare() {
  const one = await screen.findByRole('combobox', { name: 'Ledger 1' });
  await screen.findAllByRole('option', { name: 'their-ledger.pdf' });
  fireEvent.change(one, { target: { value: '1' } });
  fireEvent.change(screen.getByRole('combobox', { name: 'Ledger 2' }), { target: { value: '2' } });
  fireEvent.click(screen.getByRole('button', { name: 'Compare' }));
}

beforeEach(signIn);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('ledger compare', () => {
  it('compare renders four buckets from a response fixture', async () => {
    const calls = core(FIXTURE);
    renderPage(<Compare />);
    await runCompare();

    // two finished jobs can be chosen, the one still running cannot
    expect(screen.queryByRole('option', { name: 'still-reading.pdf' })).toBeNull();
    await waitFor(() => expect(calls.find((c) => c.path === '/compare')?.body).toEqual({ job_id_1: '1', job_id_2: '2' }));

    const matched = await screen.findByRole('table', { name: /Matched/ });
    expect(screen.getByRole('heading', { name: /Matched\s*\(2\)/ })).toBeTruthy();
    expect(screen.getByRole('heading', { name: /Only in ledger 1\s*\(1\)/ })).toBeTruthy();
    expect(screen.getByRole('heading', { name: /Only in ledger 2\s*\(0\)/ })).toBeTruthy();
    expect(screen.getByRole('heading', { name: /Amount differs\s*\(1\)/ })).toBeTruthy();
    expect(screen.getByText('None in this group.')).toBeTruthy(); // the empty bucket says so

    // amounts: Indian grouping, right-aligned in tabular cells
    const amount = within(matched).getByText('2,13,530.00');
    expect(amount.closest('td')?.className).toMatch(/\bnum\b/);
    const differs = screen.getByRole('table', { name: /Amount differs/ });
    expect(within(differs).getByText('60,000.00')).toBeTruthy();
    expect(within(differs).getByText('6,000.00')).toBeTruthy();
    expect(within(screen.getByRole('table', { name: /Only in ledger 1/ })).getByText('9,450.00')).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('compare shows the period warning when period_mismatch is true', async () => {
    core({ ...FIXTURE, period_mismatch: true });
    renderPage(<Compare />);
    await runCompare();
    const warning = await screen.findByRole('alert');
    expect(warning.textContent).toMatch(/different periods/i);
    expect(screen.getByRole('table', { name: /Matched/ })).toBeTruthy(); // the result is still shown below it
  });

  it('will not compare a ledger with itself', async () => {
    const calls = core(FIXTURE);
    renderPage(<Compare />);
    await screen.findAllByRole('option', { name: 'their-ledger.pdf' });
    fireEvent.change(screen.getByRole('combobox', { name: 'Ledger 1' }), { target: { value: '1' } });
    fireEvent.change(screen.getByRole('combobox', { name: 'Ledger 2' }), { target: { value: '1' } });
    expect((screen.getByRole('button', { name: 'Compare' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/Choose two different ledgers/)).toBeTruthy();
    expect(calls.some((c) => c.path === '/compare')).toBe(false);
  });
});
