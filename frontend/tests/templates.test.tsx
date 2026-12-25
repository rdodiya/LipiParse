import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => '/workspace/templates/',
  useSearchParams: () => new URLSearchParams('id=7'),
}));
vi.mock('@/components/FilePreview', () => ({ default: () => null }));

import JobPage from '@/app/workspace/job/page';
import Templates from '@/app/workspace/templates/page';
import { json, renderPage, signIn, stubCore } from './stubCore';

const PARTIES = [{ id: 'p1', name: 'Patel & Co' }, { id: 'p2', name: 'Mehta Textiles' }];
const ALL = [
  { id: 't1', name: 'Patel bank layout', party_id: 'p1', mapping: { date: 'Date', narration: 'Narration' } },
  { id: 't2', name: 'Mehta ledger', party_id: 'p2', mapping: { date: 'Date' } },
  { id: 't3', name: 'No party layout', party_id: null, mapping: { date: 'Date' } },
];

beforeEach(signIn);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('templates screen', () => {
  // The fake core ignores ?party_id= and returns everyone's templates: the page must still show only the chosen party's.
  const core = () =>
    stubCore(({ method, url }) => {
      if (url.pathname === '/parties') return json(PARTIES);
      if (url.pathname === '/templates' && method === 'GET') return json(ALL);
      if (url.pathname === '/templates/t1' && method === 'DELETE') return json({});
    });

  it("templates list shows only the current party's templates", async () => {
    const calls = core();
    renderPage(<Templates />);
    await screen.findByRole('option', { name: 'Mehta Textiles' });
    expect(await screen.findByText('No party layout')).toBeTruthy(); // nothing chosen: templates with no party
    expect(screen.queryByText('Patel bank layout')).toBeNull();

    fireEvent.change(screen.getByRole('combobox', { name: 'Party' }), { target: { value: 'p1' } });
    expect(await screen.findByText('Patel bank layout')).toBeTruthy();
    expect(screen.queryByText('Mehta ledger')).toBeNull();
    expect(screen.queryByText('No party layout')).toBeNull();
    expect(calls.some((c) => c.path === '/templates?party_id=p1')).toBe(true);
  });

  it('deleting a template asks first, then sends DELETE', async () => {
    const calls = core();
    renderPage(<Templates />);
    await screen.findByRole('option', { name: 'Patel & Co' });
    fireEvent.change(screen.getByRole('combobox', { name: 'Party' }), { target: { value: 'p1' } });
    const row = (await screen.findByRole('row', { name: /Patel bank layout/ })) as HTMLElement;
    fireEvent.click(within(row).getByRole('button', { name: /Delete Patel bank layout/ }));
    const dialog = await screen.findByRole('dialog');
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
    expect(row.textContent).not.toMatch(/cannot be undone/); // not in the grid
    expect(dialog.textContent).toMatch(/Delete Patel bank layout\?/);
    expect(dialog.textContent).toMatch(/cannot be undone/);
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/templates/t1')).toBe(true));
  });

  it('says what a template is and how to make one when there are none', async () => {
    stubCore(({ url }) => (url.pathname === '/templates' ? json([]) : url.pathname === '/parties' ? json(PARTIES) : undefined));
    renderPage(<Templates />);
    expect((await screen.findByText(/No saved templates/)).textContent).toMatch(/Save as template/);
  });
});

describe('Save as template on the job page', () => {
  const COLUMNS = [{ field: 'date', header: 'Date' }, { field: 'narration', header: 'Narration' }, { field: 'debit', header: 'Debit' }, { field: 'credit', header: 'Credit' }, { field: 'balance', header: 'Balance' }];
  const core = (config: Record<string, unknown> = {}) =>
    stubCore(({ method, url }) => {
      if (url.pathname === '/jobs/7') return json({ id: '7', status: 'done', name: 'April.pdf', party_id: 'p1' });
      if (url.pathname === '/jobs/7/result') return json({ revision: 1, edited_by_user: false, columns: COLUMNS, rows: [{ date: '02 Apr', narration: 'UPI', debit: 100, credit: null, balance: 900 }], checks: [] });
      if (url.pathname === '/parties') return json(PARTIES);
      if (url.pathname === '/templates' && method === 'POST') return json({ id: 't9' });
    }, config);

  it('sends {name, party_id, mapping}', async () => {
    const calls = core();
    renderPage(<JobPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Save as template' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Template name' }), { target: { value: 'April layout' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save template' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path === '/templates')).toBe(true));
    expect(calls.find((c) => c.path === '/templates')?.body).toEqual({
      name: 'April layout',
      party_id: 'p1',
      mapping: { date: 'Date', narration: 'Narration', debit: 'Debit', credit: 'Credit', balance: 'Balance' },
    });
  });

  it('is not offered when the service does not list the templates screen', async () => {
    core({ screens: [] });
    renderPage(<JobPage />);
    await screen.findByText('April.pdf');
    await screen.findByRole('button', { name: 'CSV' });
    expect(screen.queryByRole('button', { name: 'Save as template' })).toBeNull();
  });
});
