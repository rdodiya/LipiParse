import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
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
const result = (revision: number, r = rows()): JobResult => ({ revision, edited_by_user: revision > 1, columns: COLUMNS, rows: r, checks: runChecks(r, COLUMNS) });

function Page({ jobId, readOnly }: { jobId: string; readOnly?: boolean }) {
  return <ResultEditor editor={useResultEditor(jobId)} readOnly={readOnly} />;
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
    const bad = runChecks(rows(), COLUMNS);
    expect(bad.filter((c) => !c.ok).map((c) => c.row)).toEqual([6, undefined]);
    expect(bad[0].message).toMatch(/^Row 7: balance does not match\. Read 2,13,630\.00/);
    const fixed = rows();
    fixed[6].balance = 213530;
    expect(runChecks(fixed, COLUMNS).every((c) => c.ok)).toBe(true);
  });
});

describe('running balance on extracted text', () => {
  const cols = (...h: string[]) => h.map((x) => ({ field: x.toLowerCase().replace(/\W+/g, '_'), header: x }));
  const DCB = cols('Date', 'Debit', 'Credit', 'Balance');
  const mk = (...r: string[][]) => r.map(([date, debit, credit, balance]) => ({ date, debit, credit, balance }));
  const flagged = (r: Record<string, string>[], c = DCB) => runChecks(r, c).filter((x) => !x.ok && x.row !== undefined).map((x) => x.row);

  // 1,00,000.00 -> 98,750.00 (debit 1,250) -> 1,47,500.00 (credit 48,750)
  const good = mk(['a', '-', '1,00,000.00 CR', '1,00,000.00 CR'], ['b', '1,250.00 DR', '-', '98,750.00 CR'], ['c', '', '48,750.00 CR', '1,47,500.00 CR']);

  it('reads lakh grouping, CR/DR suffixes, dashes and blanks without flags', () => {
    expect(flagged(good)).toEqual([]);
    expect(runChecks(good, DCB).length).toBe(1);
  });

  it('flags a real mismatch once, and reads 2,13,530.00 as a number', () => {
    const bad = mk(['a', '', '', '2,13,530.00'], ['b', '30.00', '', '2,13,500.00'], ['c', '100', '', '2,13,300.00'], ['d', '100', '', '2,13,300.00']);
    expect(flagged(bad)).toEqual([2]);
    expect(runChecks(bad, DCB)[0].message).toMatch(/Read 2,13,300\.00.*gives 2,13,400\.00/);
  });

  it('reads thousands grouping, currency symbols, minus and parentheses', () => {
    const r = mk(['a', '', '', '$1,000.00'], ['b', '$250.50', '', '$749.50'], ['c', '', '100', '(1,000.00)']);
    expect(flagged(r)).toEqual([2]); // 749.50 + 100 = 849.50, not -1000
    const neg = mk(['a', '', '', '1,000.00'], ['b', '1,500.00', '', '-500.00'], ['c', '', '500', '₹ 0.00']);
    expect(flagged(neg)).toEqual([]);
  });

  it('a DR balance is negative and a CR balance is positive', () => {
    const r = mk(['a', '', '', '100.00 CR'], ['b', '300.00', '', '200.00 DR'], ['c', '', '250.00', '50.00 CR']);
    expect(flagged(r)).toEqual([]);
  });

  it('flags nothing it cannot read with certainty, nor the next row', () => {
    const r = mk(['a', '', '', '1,000.00'], ['b', 'abc', '', '999.00'], ['c', '', '', '5.00'], ['d', '1.00', '', '4.00']);
    expect(flagged(r)).toEqual([]); // row 2 unreadable, row 3 (depends on it) skipped, row 4 checked against row 3
    const blank = mk(['a', '', '', '1,000.00'], ['b', '1.00', '', ''], ['c', '1.00', '', '800.00'], ['d', '1.00', '', '799.00']);
    expect(flagged(blank)).toEqual([]);
  });

  it('shows nothing when a comma is used as decimal', () => {
    const r = mk(['a', '', '', '1.000,50'], ['b', '10,50', '', '990,00'], ['c', '', '', '5,00']);
    expect(runChecks(r, DCB)).toEqual([]);
  });

  it('shows nothing when the columns are not unambiguous', () => {
    const r = mk(['a', '', '', '10.00'], ['b', '1.00', '', '5.00'], ['c', '1.00', '', '3.00']);
    expect(runChecks(r, cols('Date', 'Debit', 'Credit', 'Opening Balance', 'Closing Balance'))).toEqual([]);
    expect(runChecks(r, cols('Date', 'Debit/Credit', 'Balance'))).toEqual([]);
    expect(runChecks(r, cols('Date', 'Amount', 'Balance'))).toEqual([]);
  });

  it('accepts other casings and longer names', () => {
    const c = cols('Date', 'DEBIT AMT.', 'credit amt.', 'Closing BALANCE');
    const named = (...r: string[][]) => r.map(([d, x, y, z]) => ({ date: d, debit_amt_: x, credit_amt_: y, closing_balance: z }));
    expect(flagged(named(['a', '', '', '100.00'], ['b', '10.00', '', '90.00'], ['c', '10.00', '', '80.00']), c)).toEqual([]);
    const f = runChecks(named(['a', '', '', '100.00'], ['b', '10.00', '', '90.00'], ['c', '10.00', '', '70.00'], ['d', '10.00', '', '60.00']), c);
    expect(f[0]).toMatchObject({ row: 2, field: 'closing_balance' });
  });

  it('handles a statement listed newest first', () => {
    const rev = [...good].reverse();
    expect(flagged(rev)).toEqual([]);
    const five = mk(['1', '', '10', '110'], ['2', '', '10', '120'], ['3', '', '10', '135'], ['4', '', '10', '140'], ['5', '', '10', '150']);
    expect(flagged(five)).toEqual([2]);
    expect(flagged([...five].reverse())).toEqual([2]); // newest first; 135 should be 130
  });

  it('stays silent when the order cannot be decided or nothing agrees', () => {
    const r = mk(['a', '', '', '10.00'], ['b', '', '', '10.00']);
    expect(runChecks(r, DCB)).toEqual([]);
    const junk = mk(['a', '1', '', '500'], ['b', '1', '', '90'], ['c', '1', '', '7'], ['d', '1', '', '3000']);
    expect(runChecks(junk, DCB)).toEqual([]);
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

  it('shows the document details above the grid, read only when the editor is read only', async () => {
    fake.api.get.mockResolvedValue({ ...result(1), details: [{ label: 'Account Name', value: 'Mr. A B Example', place: 'before' }] });
    render(<Page jobId="7" readOnly />);
    const group = await screen.findByRole('group');
    expect(within(group).getByText('Account Name')).toBeTruthy();
    expect(within(group).getByText('Mr. A B Example')).toBeTruthy();
    expect(within(group).queryByRole('textbox')).toBeNull();
    expect(screen.getByText('Document details')).toBeTruthy();
    expect(screen.queryByText('Text after the table')).toBeNull();
    // above the grid
    expect(group.compareDocumentPosition(screen.getByRole('table')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('shows the text after the table below the grid, as plain text', async () => {
    fake.api.get.mockResolvedValue({
      ...result(1),
      details: [
        { label: 'Account Name', value: 'Mr. A B Example', place: 'before' },
        { label: '<b>Closing note</b>', value: '', place: 'after' },
      ],
    });
    render(<Page jobId="7" readOnly />);
    const after = (await screen.findByText('Text after the table')).closest('details')!;
    const note = within(after).getByText('<b>Closing note</b>');
    // a line with no label/value pair spans both columns, in normal text colour (no muted label)
    expect(note.tagName).toBe('DD');
    expect(note.classList.contains('wide')).toBe(true);
    expect(after.querySelector('dt')).toBeNull();
    expect(readFileSync(resolve(__dirname, '../app/globals.css'), 'utf8')).toMatch(/\.doc-details dd\.wide \{[^}]*grid-column: 1 \/ -1/);
    expect(after.querySelector('b')).toBeNull();
    expect(within(after).queryByText('Account Name')).toBeNull();
    expect(screen.getAllByRole('group')).toHaveLength(2);
    expect(screen.getByRole('table').compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('shows no details section for a read-only result without details', async () => {
    fake.api.get.mockResolvedValue(result(1));
    render(<Page jobId="7" readOnly />);
    await screen.findByRole('table');
    expect(screen.queryByText('Document details')).toBeNull();
    expect(screen.queryByText('Text after the table')).toBeNull();
  });

  it('keeps many and long details in one bounded, keyboard-scrollable list above the grid', async () => {
    const long = 'A very long label '.repeat(20);
    const details = Array.from({ length: 40 }, (_, i) => ({ label: i === 0 ? long : `Field ${i}`, value: `Value ${i}`, place: 'before' as const }));
    fake.api.get.mockResolvedValue({ ...result(1), details });
    render(<Page jobId="7" readOnly />);
    const group = await screen.findByRole('group');
    expect(group.querySelectorAll('dt')).toHaveLength(40);
    const dl = group.querySelector('dl')!;
    expect(dl.tabIndex).toBe(0);
    // the bound itself lives in the stylesheet
    const css = readFileSync(resolve(__dirname, '../app/globals.css'), 'utf8');
    expect(css).toMatch(/\.doc-details dl \{[^}]*max-height: 30vh[^}]*overflow: auto/);
    expect(css).toMatch(/\.doc-details dt \{[^}]*overflow-wrap: anywhere/);
  });

  it('keeps the details after saving a revision', async () => {
    const details = [{ label: 'Account Name', value: 'Mr. A B Example', place: 'before' as const }, { label: 'Closing note', value: '', place: 'after' as const }];
    fake.api.get.mockResolvedValue({ ...result(1), details });
    fake.api.patch.mockResolvedValue({ ...result(2), details });
    render(<Page jobId="7" />);
    await screen.findByDisplayValue('Mr. A B Example');
    type(balanceInput(7), '2,13,530');
    fireEvent.click(screen.getByRole('button', { name: 'Save revision' }));
    await screen.findByText(/revision 2, edited by you/i);
    expect(screen.getByDisplayValue('Mr. A B Example')).toBeTruthy();
    expect(screen.getByDisplayValue('Closing note')).toBeTruthy();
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
