import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { runChecks, type JobResult } from '@/lib/results';

const fake = vi.hoisted(() => ({
  api: { get: vi.fn(), patch: vi.fn(), blob: vi.fn() },
  query: new URLSearchParams(),
}));
vi.mock('@/lib/auth', () => ({ useAuth: () => ({ api: fake.api }) }));
vi.mock('next/navigation', () => ({ useSearchParams: () => fake.query }));
// The real preview is covered by preview.test.tsx; here it is a stand-in that holds one line of the original.
vi.mock('@/components/FilePreview', () => ({
  default: ({ fileName }: { fileName: string }) => (
    <section aria-label="Original"><p>{fileName}</p><div className="doc"><table><tbody><tr><td>02 Apr</td><td>UPI / Sharma Traders</td></tr><tr><td>03 Apr</td><td>NEFT / Patel &amp; Co</td></tr></tbody></table></div></section>
  ),
}));

import JobPage from '@/app/workspace/job/page';

const COLUMNS = ['date', 'narration', 'debit', 'credit', 'balance'].map((f) => ({ field: f, header: f[0].toUpperCase() + f.slice(1) }));
const rows = () => [
  { date: '02 Apr', narration: 'UPI / Sharma Traders', debit: 12000, credit: null, balance: 112500 },
  { date: '03 Apr', narration: 'NEFT / Patel & Co', debit: null, credit: 45000, balance: 157500 },
  { date: '05 Apr', narration: 'Not in the original', debit: 18000, credit: null, balance: 139500 },
];
const result = (revision: number, r = rows()): JobResult => ({ revision, edited_by_user: revision > 1, columns: COLUMNS, rows: r, checks: runChecks(r, COLUMNS) });
const job = (status: string, extra = {}) => ({ id: '7', status, name: 'April statement.pdf', ...extra });

/** Serves the endpoints the page uses. */
function serve(j: object, res: JobResult = result(1)) {
  fake.api.get.mockImplementation(async (path: string) => {
    if (path === '/jobs/7') return j;
    if (path === '/jobs/7/result') return res;
    if (path === '/parties') return [{ id: 'p1', name: 'Patel & Co' }];
    throw new ApiError('not_found', 'No such job.', false, 404);
  });
}
const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <JobPage />
    </QueryClientProvider>,
  );
const input = (name: string) => screen.getByRole('textbox', { name }) as HTMLInputElement;
function type(el: HTMLInputElement, text: string) {
  fireEvent.focus(el);
  fireEvent.change(el, { target: { value: text } });
  fireEvent.keyDown(el, { key: 'Enter' });
}

let downloads: string[];
beforeEach(() => {
  fake.query = new URLSearchParams('id=7');
  downloads = [];
  localStorage.clear();
  URL.createObjectURL = vi.fn(() => 'blob:x');
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { downloads.push(this.download); });
  fake.api.blob.mockResolvedValue(new Blob(['a,b']));
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  for (const f of [fake.api.get, fake.api.patch, fake.api.blob]) f.mockReset();
});

describe('job page', () => {
  it('without an id it says "No job selected" and links to Upload', () => {
    fake.query = new URLSearchParams();
    renderPage();
    expect(screen.getByText('No job selected')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Upload' }).getAttribute('href')).toMatch(/^\/workspace\/?$/);
    expect(fake.api.get).not.toHaveBeenCalled();
  });

  it('an unknown id says the job was not found, with a link to Upload', async () => {
    fake.query = new URLSearchParams('id=999');
    serve(job('done'));
    renderPage();
    expect(await screen.findByText(/job was not found/i)).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Upload' })).toBeTruthy();
  });

  it('an error that stops the polling is shown with a Retry that starts it again', async () => {
    fake.api.get.mockRejectedValue(new ApiError('forbidden', 'Not allowed.', false, 403));
    renderPage();
    expect(await screen.findByText(/could not be loaded/i)).toBeTruthy();
    expect(screen.queryByText('Reading the document')).toBeNull();
    serve(job('running'));
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByText('Reading the document')).toBeTruthy();
  });

  it('while the job is queued it shows the status and does not ask for a result', async () => {
    serve(job('queued'));
    renderPage();
    expect(await screen.findByText('Waiting in queue')).toBeTruthy();
    expect(fake.api.get).not.toHaveBeenCalledWith('/jobs/7/result', undefined);
  });

  it('a failed job shows the server message and a way to upload again', async () => {
    serve(job('failed', { error: { code: 'ocr_failed', message: 'The text could not be read from this file.' } }));
    renderPage();
    expect(await screen.findByText(/The text could not be read from this file\./)).toBeTruthy();
    expect(screen.getByRole('link', { name: /Upload another file/ }).getAttribute('href')).toMatch(/^\/workspace\/?$/);
  });

  it('a done job shows title, party, original beside the data, and the status line', async () => {
    serve(job('done', { party_id: 'p1' }));
    renderPage();
    expect(await screen.findByRole('heading', { name: 'April statement.pdf' })).toBeTruthy();
    expect(await screen.findByText(/Party: Patel & Co/)).toBeTruthy();
    expect(await screen.findByText('Revision 1')).toBeTruthy();
    expect(screen.getByRole('region', { name: 'Original' })).toBeTruthy();
    expect(screen.getByRole('group', { name: 'View' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Split view' }).getAttribute('aria-pressed')).toBe('true');
  });

  it('the Editor toggle hides the original and is remembered', async () => {
    serve(job('done'));
    const first = renderPage();
    await screen.findByText('Revision 1');
    fireEvent.click(screen.getByRole('button', { name: 'Editor' }));
    expect(screen.getByRole('button', { name: 'Editor' }).getAttribute('aria-pressed')).toBe('true');
    expect((screen.getByRole('region', { name: 'Original', hidden: true }).parentElement as HTMLElement).hidden).toBe(true);
    expect(localStorage.getItem('lp-job-view')).toBe('editor');
    first.unmount();

    renderPage();
    await screen.findByText('Revision 1');
    await waitFor(() => expect(screen.getByRole('button', { name: 'Editor' }).getAttribute('aria-pressed')).toBe('true'));
  });

  it('exports the saved revision straight away when there are no unsaved edits', async () => {
    serve(job('done'));
    renderPage();
    await screen.findByText('Revision 1');
    expect(screen.getByText('Export the latest saved revision')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Excel' }));
    await waitFor(() => expect(downloads).toEqual(['April statement.xlsx']));
    expect(fake.api.blob).toHaveBeenCalledWith('/jobs/7/export?format=xlsx');
    expect(fake.api.patch).not.toHaveBeenCalled();
  });

  it('export saves unsaved edits as a revision first', async () => {
    serve(job('done'));
    fake.api.patch.mockResolvedValue(result(2));
    renderPage();
    await screen.findByText('Revision 1');
    type(input('Balance, row 3'), '139,000');
    expect(await screen.findByText('Unsaved changes')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'CSV' }));
    await waitFor(() => expect(downloads).toEqual(['April statement.csv']));
    expect(fake.api.patch).toHaveBeenCalledTimes(1);
    expect(fake.api.patch.mock.invocationCallOrder[0]).toBeLessThan(fake.api.blob.mock.invocationCallOrder[0]);
    expect(fake.api.blob).toHaveBeenCalledWith('/jobs/7/export?format=csv');
  });

  it('export does not download when the save fails, and keeps the edits', async () => {
    serve(job('done'));
    fake.api.patch.mockRejectedValue(new ApiError('stale_revision', 'Someone else saved a newer revision.', false, 409));
    renderPage();
    await screen.findByText('Revision 1');
    type(input('Balance, row 3'), '139,000');
    fireEvent.click(screen.getByRole('button', { name: 'Markdown' }));
    expect(await screen.findByText('Someone else saved a newer revision.')).toBeTruthy();
    expect(fake.api.blob).not.toHaveBeenCalled();
    expect(downloads).toEqual([]);
    expect(input('Balance, row 3').value).toBe('1,39,000.00');
  });

  it('a failed export says so', async () => {
    serve(job('done'));
    fake.api.blob.mockRejectedValue(new ApiError('internal', 'The export could not be built.', true, 500));
    renderPage();
    await screen.findByText('Revision 1');
    fireEvent.click(screen.getByRole('button', { name: 'Markdown' }));
    expect(await screen.findAllByText('The export could not be built.')).not.toHaveLength(0);
    expect(downloads).toEqual([]);
  });

  it('selecting a row highlights the matching line of the original, and does not break when there is none', async () => {
    serve(job('done'));
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    renderPage();
    await screen.findByText('Revision 1');
    fireEvent.focus(input('Narration, row 2'));
    const line = screen.getByText('NEFT / Patel & Co').closest('tr')!;
    await waitFor(() => expect(line.className).toMatch(/line-hl/));
    expect(scroll).toHaveBeenCalledWith({ behavior: expect.any(String), block: 'center' });

    fireEvent.focus(input('Narration, row 1'));
    await waitFor(() => expect(screen.getByText('UPI / Sharma Traders').closest('tr')!.className).toMatch(/line-hl/));
    expect(line.className).not.toMatch(/line-hl/);

    fireEvent.focus(input('Narration, row 3')); // not in the original: nothing is highlighted, nothing throws
    await waitFor(() => expect(document.querySelector('.line-hl')).toBeNull());
    expect(screen.getByRole('textbox', { name: 'Narration, row 3' })).toBeTruthy();
  });
});
