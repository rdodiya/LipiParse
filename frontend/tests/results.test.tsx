import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, createApi } from '@/lib/api';

const fake = vi.hoisted(() => ({ api: { get: vi.fn(), patch: vi.fn() } }));
vi.mock('@/lib/auth', () => ({ useAuth: () => ({ api: fake.api }) }));

import ChecksPanel from '@/components/ChecksPanel';
import ResultEditor from '@/components/ResultEditor';
import { formatMoney, parseMoney, runChecks, saveEdit, type JobResult } from '@/lib/results';
import { useResultEditor } from '@/lib/useResultEditor';

// Same sample as the mock core: row 7's balance is misread as 2,13,630.00 (the original says 2,13,530.00).
const SAMPLE: [string, string, number, number, number][] = [
  ['02 Apr', 'UPI / Sharma Traders', 12000, 0, 112500],
  ['03 Apr', 'NEFT / Patel & Co', 0, 45000, 157500],
  ['05 Apr', 'Rent', 18000, 0, 139500],
  ['08 Apr', 'GST payment, CGST', 9450, 0, 130050],
  ['09 Apr', 'IMPS / Mehta Textiles', 0, 27300, 157350],
  ['12 Apr', 'Electricity', 3820, 0, 153530],
  ['15 Apr', 'NEFT / Shah Brothers', 0, 60000, 213630],
  ['18 Apr', 'Cheque 004512', 15000, 0, 198530],
  ['21 Apr', 'UPI / Chai Point', 240, 0, 198290],
  ['25 Apr', 'Salaries', 42000, 0, 156290],
];
const rows = () => SAMPLE.map(([date, narration, dr, cr, balance]) => ({ date, narration, debit: dr || null, credit: cr || null, balance }));
const COLUMNS = ['date', 'narration', 'debit', 'credit', 'balance'].map((f) => ({ field: f, header: f[0].toUpperCase() + f.slice(1) }));
const result = (revision: number, r = rows()): JobResult => ({ revision, edited_by_user: revision > 1, columns: COLUMNS, rows: r, checks: runChecks(r) });

function Page({ jobId }: { jobId: string }) {
  return <ResultEditor editor={useResultEditor(jobId)} />;
}
const balanceInput = (row: number) => screen.getByRole('textbox', { name: `Balance, row ${row}` }) as HTMLInputElement;
function type(input: HTMLInputElement, text: string) {
  fireEvent.focus(input);
  fireEvent.change(input, { target: { value: text } });
  fireEvent.keyDown(input, { key: 'Enter' });
}

afterEach(() => {
  cleanup();
  fake.api.get.mockReset();
  fake.api.patch.mockReset();
  vi.unstubAllGlobals();
});

describe('money and checks', () => {
  it('formatMoney uses Indian grouping and two decimals', () => {
    expect(formatMoney(213530)).toBe('2,13,530.00');
    expect(formatMoney(null)).toBe('');
  });

  it('parseMoney accepts grouped figures and rejects text', () => {
    expect(parseMoney('2,13,530.00')).toBe(213530);
    expect(parseMoney(' ₹ 240.5 ')).toBe(240.5);
    expect(parseMoney('')).toBeNull();
    expect(parseMoney('abc')).toBeNaN();
    expect(parseMoney('1.234')).toBeNaN();
  });

  it('runChecks flags row 7 of the sample and clears it when corrected', () => {
    const bad = runChecks(rows());
    expect(bad.filter((c) => !c.ok).map((c) => c.row)).toEqual([6, undefined]);
    expect(bad[0].message).toMatch(/^Row 7: balance does not match\. Read 2,13,630\.00/);
    const fixed = rows();
    fixed[6].balance = 213530;
    expect(runChecks(fixed).every((c) => c.ok)).toBe(true);
  });
});

describe('saveEdit', () => {
  it('saveEdit sends base_revision and returns the new revision', async () => {
    fake.api.patch.mockResolvedValue(result(2));
    const out = await saveEdit(fake.api as never, '7', 1, rows());
    expect(fake.api.patch).toHaveBeenCalledWith('/jobs/7/result', { base_revision: 1, rows: rows() });
    expect(out.revision).toBe(2);
  });

  it('saveEdit surfaces stale_revision as ApiError with status 409', async () => {
    const body = { code: 'stale_revision', message: 'Someone else saved a newer revision.', retryable: false };
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status: 409 })));
    const api = createApi({ apiBase: 'http://api' }, () => 't', () => {});
    const err = await saveEdit(api, '7', 1, rows()).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 409, code: 'stale_revision' });
  });
});

describe('ChecksPanel', () => {
  it('ChecksPanel lists failed checks before passed ones', () => {
    const onSelectRow = vi.fn();
    const checks = [
      { id: 'summary', ok: true, message: 'Running balance. 9 rows agree' },
      { id: 'balance-7', ok: false, row: 6, message: 'Row 7: balance does not match. Read 2,13,630.00' },
    ];
    render(<ChecksPanel checks={checks} onSelectRow={onSelectRow} />);
    const items = screen.getAllByRole('listitem');
    expect(items[0].textContent).toMatch(/Row 7/);
    expect(items[1].textContent).toMatch(/Running balance/);
    fireEvent.click(within(items[0]).getByRole('button'));
    expect(onSelectRow).toHaveBeenCalledWith(6);
  });
});

describe('ResultEditor', () => {
  it('a result with edited_by_user shows the label "edited by you"', async () => {
    fake.api.get.mockResolvedValue(result(2));
    render(<Page jobId="7" />);
    expect(await screen.findByText(/revision 2, edited by you/i)).toBeTruthy();
    expect(fake.api.get).toHaveBeenCalledWith('/jobs/7/result', undefined);
  });

  it('editing row 7 balance clears its failure and marks the change unsaved', async () => {
    fake.api.get.mockResolvedValue(result(1));
    render(<Page jobId="7" />);
    await screen.findByText('1 row needs review');
    expect(balanceInput(7).closest('tr')!.className).toMatch(/is-fail/);
    type(balanceInput(7), '2,13,530');
    expect(balanceInput(7).value).toBe('2,13,530.00');
    expect(balanceInput(7).closest('tr')!.className).not.toMatch(/is-fail/);
    expect(screen.getByText('All rows pass. Ready to export')).toBeTruthy();
    expect(screen.getByText('Unsaved changes')).toBeTruthy();
  });

  it('an invalid number reverts the cell with a message', async () => {
    fake.api.get.mockResolvedValue(result(1));
    render(<Page jobId="7" />);
    await screen.findByText('1 row needs review');
    type(balanceInput(7), 'two lakh');
    expect(balanceInput(7).value).toBe('2,13,630.00');
    expect(screen.getByText(/Enter a number, for example 2,13,530\.00/)).toBeTruthy();
    expect(screen.queryByText('Unsaved changes')).toBeNull();
  });

  it('on stale_revision the page offers Reload and keeps the user\'s typed edits until they choose', async () => {
    fake.api.get.mockResolvedValueOnce(result(1));
    fake.api.patch.mockRejectedValue(new ApiError('stale_revision', 'Someone else saved a newer revision.', false, 409));
    render(<Page jobId="7" />);
    await screen.findByText('1 row needs review');
    type(balanceInput(7), '2,13,530');
    fireEvent.click(screen.getByRole('button', { name: 'Save revision' }));
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toMatch(/newer revision/);
    expect(balanceInput(7).value).toBe('2,13,530.00');
    expect(screen.getByText('Unsaved changes')).toBeTruthy();
    expect(fake.api.get).toHaveBeenCalledTimes(1);

    const newer = rows();
    newer[0].narration = 'Changed in the other tab';
    fake.api.get.mockResolvedValueOnce(result(2, newer));
    fireEvent.click(within(alert).getByRole('button', { name: /reload/i }));
    await waitFor(() => expect(balanceInput(7).value).toBe('2,13,630.00'));
    expect(screen.getByDisplayValue('Changed in the other tab')).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('Revert to original saves revision 1 rows as a new revision', async () => {
    const edited = rows();
    edited[6].balance = 213530;
    fake.api.get.mockResolvedValueOnce(result(2, edited)).mockResolvedValueOnce(result(1));
    fake.api.patch.mockResolvedValue(result(3));
    render(<Page jobId="7" />);
    await screen.findByText('All rows pass. Ready to export');
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Revert to original' })));
    expect(fake.api.get).toHaveBeenLastCalledWith('/jobs/7/result', { revision: '1' });
    expect(fake.api.patch).toHaveBeenCalledWith('/jobs/7/result', { base_revision: 2, rows: rows() });
    expect(await screen.findByText(/Revision 3/)).toBeTruthy();
    expect(screen.getByText('Restored original OCR output')).toBeTruthy();
  });
});
