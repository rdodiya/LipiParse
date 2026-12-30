import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => '/workspace/history/',
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

import Providers from '@/app/providers';
import History from '@/app/workspace/history/page';
import Settings from '@/app/workspace/settings/page';
import PartyPicker from '@/components/PartyPicker';
import UploadBox from '@/components/UploadBox';
import { RequireConfig } from '@/lib/configContext';

const json = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body }) as Response;
const baseConfig = { brand: { name: 'LipiParse' }, documentTypes: [], limits: { maxPages: 3, maxFileMb: 10 }, screens: [] };

const PARTIES = [{ id: 'p1', name: 'Patel & Co' }, { id: 'p2', name: 'Mehta Textiles' }];
const JOBS = [
  { id: '1', name: 'april.pdf', status: 'done', party_id: 'p1', created_at: '2026-12-19T10:00:00Z', edited_by_user: true, drive_status: 'failed' },
  { id: '2', name: 'march.pdf', status: 'done', party_id: 'p2', created_at: '2026-12-17T10:00:00Z', drive_status: 'done' },
  { id: '3', name: 'broken.pdf', status: 'failed', created_at: '2026-12-16T10:00:00Z' },
];

type Calls = { method: string; path: string; body?: unknown }[];

/** Fake core: records every request after the config calls; answers the history, search, parties and settings routes. */
function stubCore(opts: { config?: Record<string, unknown>; settings?: Record<string, unknown>; searchStatus?: number; jobs?: unknown[]; onDelete?: () => Promise<Response> } = {}) {
  const calls: Calls = [];
  const parties = [...PARTIES];
  const settings = { keep_history: true, ...opts.settings };
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const url = new URL(input, 'http://api.test'); // config.json is fetched with a relative URL
      if (url.pathname.endsWith('/config.json')) return json({ apiBase: 'http://api.test' });
      if (url.pathname === '/public-config') return json({ ...baseConfig, ...opts.config });
      const method = init?.method ?? 'GET';
      const body = typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body;
      calls.push({ method, path: url.pathname + url.search, body });
      const { pathname: p } = url;
      if (p === '/jobs' && method === 'GET') {
        const party = url.searchParams.get('party_id');
        return json((opts.jobs ?? JOBS).filter((j) => !party || (j as { party_id?: string }).party_id === party));
      }
      if (p === '/search') {
        if (opts.searchStatus) return json({ code: 'internal', message: 'Search is down.', retryable: true }, opts.searchStatus);
        const q = url.searchParams.get('q') ?? '';
        if (q === 'april') return json([{ job_id: '1', job_name: 'april.pdf', row: null, text: 'april.pdf' }]); // only the job name matched
        return json(q === 'nomatch' ? [] : [{ job_id: '1', job_name: 'april.pdf', row: 2, text: 'GST payment, CGST' }]);
      }
      if (p === '/parties' && method === 'GET') return json(parties);
      if (p === '/parties' && method === 'POST') {
        const party = { id: 'p9', name: (body as { name: string }).name };
        parties.push(party);
        return json(party);
      }
      if (p === '/me/settings' && method === 'GET') return json(settings);
      if (p === '/me/settings' && method === 'PUT') return json(Object.assign(settings, body));
      if (p === '/jobs/1/drive/retry' && method === 'POST') return json({ ...JOBS[0], drive_status: 'pending' });
      if (/^\/jobs\/\d+$/.test(p) && method === 'DELETE') return opts.onDelete ? opts.onDelete() : json({}, 200);
      if (p === '/jobs' && method === 'POST') return json({ id: '200', status: 'queued', name: 'april.pdf' });
      return json({ code: 'not_found', message: 'No such endpoint.' }, 404);
    }),
  );
  return calls;
}

const renderPage = (ui: React.ReactNode) =>
  render(
    <Providers>
      <RequireConfig>{ui}</RequireConfig>
    </Providers>,
  );
const searchCalls = (calls: Calls) => calls.filter((c) => c.path.startsWith('/search'));

beforeEach(() => {
  sessionStorage.clear();
  sessionStorage.setItem('lp-token', 'dev-token');
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe('history and search', () => {
  it('lists jobs with party, status and the edited label; opening a job goes to the job page', async () => {
    stubCore();
    renderPage(<History />);
    const table = await screen.findByRole('table');
    const april = within(table).getByRole('row', { name: /april\.pdf/ });
    expect(april.textContent).toContain('Patel & Co');
    expect(april.textContent).toContain('Edited by you');
    expect(within(table).getByRole('row', { name: /broken\.pdf/ }).textContent).toContain('Failed');
    expect(within(table).getByRole('link', { name: 'april.pdf' }).getAttribute('href')).toMatch(/\/workspace\/job\/?\?id=1$/);
    expect(within(april).getByRole('link', { name: /Preview/ }).getAttribute('href')).toMatch(/\?id=1$/);
  });

  it('search is debounced and sends one request for fast typing', async () => {
    const calls = stubCore();
    renderPage(<History />);
    const box = await screen.findByRole('searchbox', { name: 'Search inside your documents' });
    await screen.findByRole('table');
    for (const v of ['g', 'gs', 'gst']) fireEvent.change(box, { target: { value: v } });
    await new Promise((r) => setTimeout(r, 100));
    expect(searchCalls(calls)).toHaveLength(0); // still inside the 300 ms window
    const hit = await screen.findByText(/payment/, undefined, { timeout: 2000 });
    expect(searchCalls(calls)).toHaveLength(1);
    expect(searchCalls(calls)[0].path).toBe('/search?q=gst');
    // job name, party and the matched snippet are shown, and the hit opens the job
    const item = hit.closest('li')!;
    expect(item.textContent).toContain('april.pdf');
    expect(item.textContent).toContain('Patel & Co');
    expect(within(item).getByRole('link', { name: /april\.pdf/ }).getAttribute('href')).toMatch(/\?id=1$/);
  });

  it('a hit on the job name alone says "Job name", not a row number', async () => {
    stubCore();
    renderPage(<History />);
    fireEvent.change(await screen.findByRole('searchbox', { name: 'Search inside your documents' }), { target: { value: 'april' } });
    const item = (await screen.findByRole('link', { name: /april\.pdf/ }, { timeout: 2000 })).closest('li')!;
    expect(item.textContent).toContain('Job name');
    expect(item.textContent).not.toMatch(/row|NaN/);
    // a row hit still shows its 1-based row
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search inside your documents' }), { target: { value: 'gst' } });
    const rowHit = (await screen.findByText(/payment/, undefined, { timeout: 2000 })).closest('li')!;
    expect(rowHit.textContent).toContain('row 3');
  });

  it('says what happened and what to do when nothing matches or search fails', async () => {
    stubCore();
    renderPage(<History />);
    const box = await screen.findByRole('searchbox', { name: 'Search inside your documents' });
    fireEvent.change(box, { target: { value: 'nomatch' } });
    expect((await screen.findByText(/No document contains/, undefined, { timeout: 2000 })).textContent).toMatch(/Try another word/);
    cleanup();

    stubCore({ searchStatus: 500 });
    renderPage(<History />);
    fireEvent.change(await screen.findByRole('searchbox', { name: 'Search inside your documents' }), { target: { value: 'gst' } });
    const alert = await screen.findByRole('alert', undefined, { timeout: 2000 });
    expect(alert.textContent).toMatch(/Search could not run/);
    expect(within(alert).getByRole('button', { name: 'Try again' })).toBeTruthy();
  });

  it('history filters by party', async () => {
    const calls = stubCore();
    renderPage(<History />);
    await screen.findByRole('table');
    await screen.findByRole('option', { name: 'Mehta Textiles' });
    fireEvent.change(screen.getByRole('combobox', { name: 'Party' }), { target: { value: 'p2' } });
    expect(await screen.findByRole('link', { name: 'march.pdf' })).toBeTruthy();
    expect(screen.queryByRole('link', { name: 'april.pdf' })).toBeNull();
    expect(calls.some((c) => c.path === '/jobs?party_id=p2')).toBe(true);
  });

  it('says so when the history is empty, with the way forward', async () => {
    stubCore({ jobs: [] });
    renderPage(<History />);
    expect((await screen.findByText(/No jobs here yet/)).textContent).toMatch(/Upload/);
  });

  it('deleting a job asks in a dialog first, then sends DELETE', async () => {
    const calls = stubCore();
    renderPage(<History />);
    const row = (await screen.findByRole('row', { name: /march\.pdf/ })) as HTMLElement;
    const opener = within(row).getByRole('button', { name: /Delete march\.pdf/ });
    opener.focus();
    fireEvent.click(opener);
    const dialog = await screen.findByRole('dialog');
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
    expect(row.textContent).not.toMatch(/cannot be undone/); // not in the grid
    expect(dialog.textContent).toMatch(/Delete march\.pdf\?/);
    expect(dialog.textContent).toMatch(/cannot be undone/);
    expect(document.activeElement).toBe(within(dialog).getByRole('button', { name: 'Cancel' }));
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/jobs/2')).toBe(true));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('Cancel and Escape close the delete dialog without deleting, and focus goes back to the button', async () => {
    const calls = stubCore();
    renderPage(<History />);
    const row = (await screen.findByRole('row', { name: /march\.pdf/ })) as HTMLElement;
    const opener = within(row).getByRole('button', { name: /Delete march\.pdf/ });
    opener.focus();
    fireEvent.click(opener);
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(document.activeElement).toBe(opener);

    fireEvent.click(opener);
    fireEvent(await screen.findByRole('dialog'), new Event('cancel', { cancelable: true })); // what Escape sends
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(document.activeElement).toBe(opener);
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
  });

  it('a failed delete keeps the dialog open with the error, and the buttons are off while it runs', async () => {
    let fail!: (r: Response) => void;
    stubCore({ onDelete: () => new Promise<Response>((r) => { fail = r; }) });
    renderPage(<History />);
    fireEvent.click(within((await screen.findByRole('row', { name: /march\.pdf/ })) as HTMLElement).getByRole('button', { name: /Delete march\.pdf/ }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete' }));
    await waitFor(() => expect((within(dialog).getByRole('button', { name: 'Delete' }) as HTMLButtonElement).disabled).toBe(true));
    expect((within(dialog).getByRole('button', { name: 'Cancel' }) as HTMLButtonElement).disabled).toBe(true);
    fail(json({ code: 'boom', message: 'Server said no.' }, 500));
    expect((await within(dialog).findByRole('alert')).textContent).toMatch(/march\.pdf could not be deleted\. Server said no\./);
    expect((within(dialog).getByRole('button', { name: 'Cancel' }) as HTMLButtonElement).disabled).toBe(false);
  });

  it('a job with drive_status failed shows Retry (Drive switched on at build time)', async () => {
    vi.stubEnv('NEXT_PUBLIC_DRIVE', '1');
    const calls = stubCore({ config: { drive: true } });
    renderPage(<History />);
    const failed = await screen.findByRole('row', { name: /april\.pdf/ });
    expect(failed.textContent).toMatch(/Failed to save/);
    fireEvent.click(within(failed).getByRole('button', { name: /Retry/ }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path === '/jobs/1/drive/retry')).toBe(true));
    // a job saved to Drive shows Saved, with no Retry
    expect(within(screen.getByRole('row', { name: /march\.pdf/ })).queryByRole('button', { name: /Retry/ })).toBeNull();
  });

  it('has no Drive column or Retry while Drive is planned, even if the service says it offers Drive', async () => {
    stubCore({ config: { drive: true } });
    renderPage(<History />);
    await screen.findByRole('table');
    expect(screen.queryByRole('columnheader', { name: 'Drive' })).toBeNull();
    expect(screen.queryByRole('button', { name: /Retry/ })).toBeNull();
    expect(document.body.textContent).not.toMatch(/Failed to save|Saved/);
  });

  it('has no Drive column when the service does not offer Drive', async () => {
    vi.stubEnv('NEXT_PUBLIC_DRIVE', '1');
    stubCore();
    renderPage(<History />);
    await screen.findByRole('table');
    expect(screen.queryByRole('columnheader', { name: 'Drive' })).toBeNull();
    expect(screen.queryByRole('button', { name: /Retry/ })).toBeNull();
  });
});

describe('settings', () => {
  it('turning keep_history off shows the 7-day warning and sends PUT only after confirm', async () => {
    const calls = stubCore();
    renderPage(<Settings />);
    const toggle = await screen.findByRole('switch', { name: /Keep history/ });
    expect((toggle as HTMLInputElement).checked).toBe(true);
    expect(screen.getByText(/kept 30 days/)).toBeTruthy();
    expect(screen.getByText(/Your file and everything read from it is stored encrypted/)).toBeTruthy();

    fireEvent.click(toggle);
    const warn = await screen.findByRole('alertdialog');
    expect(warn.textContent).toMatch(/7 days/);
    expect(warn.textContent).toMatch(/cannot be recovered/);
    expect(calls.some((c) => c.method === 'PUT')).toBe(false);

    // cancel: nothing sent, the switch stays on
    fireEvent.click(within(warn).getByRole('button', { name: 'Keep history on' }));
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(calls.some((c) => c.method === 'PUT')).toBe(false);
    expect((screen.getByRole('switch', { name: /Keep history/ }) as HTMLInputElement).checked).toBe(true);

    // confirm: PUT with keep_history false
    fireEvent.click(screen.getByRole('switch', { name: /Keep history/ }));
    fireEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Turn history off' }));
    await waitFor(() => expect(calls.filter((c) => c.method === 'PUT')).toHaveLength(1));
    expect(calls.find((c) => c.method === 'PUT')).toMatchObject({ path: '/me/settings', body: { keep_history: false } });
    await waitFor(() => expect(screen.getByText(/deleted after 7 days/)).toBeTruthy());
    expect((screen.getByRole('switch', { name: /Keep history/ }) as HTMLInputElement).checked).toBe(false);
  });

  it('turning history back on needs no warning and cancels the deletion', async () => {
    const calls = stubCore({ settings: { keep_history: false } });
    renderPage(<Settings />);
    fireEvent.click(await screen.findByRole('switch', { name: /Keep history/ }));
    await waitFor(() => expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({ keep_history: true }));
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('shows Google Drive as Planned with no controls, whatever the service reports', async () => {
    const calls = stubCore({ config: { drive: true }, settings: { drive_connected: true, drive_reconnect_needed: true } });
    renderPage(<Settings />);
    await screen.findByRole('switch', { name: /Keep history/ });
    const drive = screen.getByRole('region', { name: /^Google Drive/ });
    expect(within(drive).getByText('Planned')).toBeTruthy();
    expect(drive.textContent).toMatch(/planned/i);
    expect(drive.textContent).not.toMatch(/connected|disconnect|reconnect/i);
    expect(within(drive).queryByRole('button')).toBeNull();
    expect(within(drive).queryByRole('checkbox')).toBeNull();
    expect(calls.some((c) => c.path.startsWith('/me/drive'))).toBe(false);
  });

  it('offers connect and disconnect for Drive only when it is switched on at build time and by the service', async () => {
    vi.stubEnv('NEXT_PUBLIC_DRIVE', '1');
    const calls = stubCore({ config: { drive: true } });
    renderPage(<Settings />);
    fireEvent.click(await screen.findByRole('button', { name: 'Connect Google Drive' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path === '/me/drive/connect')).toBe(true));
  });

  it('shows the problem and a retry when settings cannot be loaded', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        if (input.endsWith('/config.json')) return json({ apiBase: 'http://api.test' });
        if (input.endsWith('/public-config')) return json(baseConfig);
        return json({ code: 'internal', message: 'Settings are down.', retryable: true }, 500);
      }),
    );
    renderPage(<Settings />);
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toMatch(/Settings could not be loaded/);
    expect(within(alert).getByRole('button', { name: 'Try again' })).toBeTruthy();
  });
});

describe('PartyPicker', () => {
  it('lists parties, picks one, and creates a new one inline', async () => {
    const calls = stubCore();
    const onChange = vi.fn();
    renderPage(<PartyPicker value="" onChange={onChange} />);
    const select = await screen.findByRole('combobox', { name: 'Party' });
    await screen.findByRole('option', { name: 'Mehta Textiles' });
    fireEvent.change(select, { target: { value: 'p2' } });
    expect(onChange).toHaveBeenLastCalledWith('p2');

    fireEvent.click(screen.getByRole('button', { name: 'New party' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Party name' }), { target: { value: 'Shah Brothers' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add party' }));
    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith('p9'));
    expect(calls.find((c) => c.method === 'POST' && c.path === '/parties')?.body).toEqual({ name: 'Shah Brothers' });
  });

  it('the upload sends party_id when a party is chosen', async () => {
    const calls = stubCore();
    renderPage(<UploadBox limits={baseConfig.limits} partyId="p1" onStarted={() => {}} />);
    await screen.findByText('Drop a PDF, image or Word file here');
    const input = document.querySelector('input[type=file]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(['%PDF-1.4 x'], 'april.pdf', { type: 'application/pdf' })] } });
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path === '/jobs')).toBe(true));
    const form = calls.find((c) => c.method === 'POST' && c.path === '/jobs')!.body as FormData;
    expect(form.get('party_id')).toBe('p1');
  });

  it('keeps working without a party when parties cannot be loaded', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        if (input.endsWith('/config.json')) return json({ apiBase: 'http://api.test' });
        if (input.endsWith('/public-config')) return json(baseConfig);
        return json({ code: 'internal', message: 'Down.', retryable: true }, 500);
      }),
    );
    renderPage(<PartyPicker value="" onChange={() => {}} />);
    expect((await screen.findByText(/Parties could not be loaded/)).textContent).toMatch(/without one/);
  });
});
