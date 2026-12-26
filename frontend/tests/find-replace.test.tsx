import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const fake = vi.hoisted(() => ({ api: { get: vi.fn(), patch: vi.fn() } }));
vi.mock('@/lib/auth', () => ({ useAuth: () => ({ api: fake.api }) }));

import ResultEditor from '@/components/ResultEditor';
import { findHits, findRegex, planReplace, rowsShown } from '@/lib/findReplace';
import { runChecks, type JobResult } from '@/lib/results';
import { useResultEditor } from '@/lib/useResultEditor';

const COLUMNS = ['date', 'narration', 'debit', 'credit', 'balance'].map((f) => ({ field: f, header: f[0].toUpperCase() + f.slice(1) }));
const rows = (): JobResult['rows'] => [
  { date: '02 Apr', narration: 'UPI / Sharma Traders', debit: 12000, credit: null, balance: 112500 },
  { date: '03 Apr', narration: 'NEFT / Patel & Co', debit: null, credit: 45000, balance: 157500 },
  { date: '05 Apr', narration: 'NEFT / Shah Brothers', debit: 18000, credit: null, balance: 139500 },
  { date: '06 Apr', narration: 'રાજેશ ટ્રેડર્સ / neft', debit: null, credit: 500, balance: 140000 },
  { date: '07 Apr', narration: 'राजेश के लिए Rent', debit: 4000, credit: null, balance: 136000 },
];
const result = (r = rows(), details: JobResult['details'] = []): JobResult => ({ revision: 1, edited_by_user: false, columns: COLUMNS, rows: r, checks: runChecks(r, COLUMNS), details });

function Page() {
  return <ResultEditor editor={useResultEditor('7')} />;
}
const input = (name: string) => screen.getByRole('textbox', { name }) as HTMLInputElement;
const cell = (field: string, row: number) => input(`${field[0].toUpperCase() + field.slice(1)}, row ${row}`);
const btn = (name: string) => screen.getByRole('button', { name });

async function open() {
  fake.api.get.mockResolvedValue(result());
  render(<Page />);
  await screen.findByRole('textbox', { name: 'Narration, row 1' });
  fireEvent.click(btn('Find and replace'));
}
const setFind = (v: string) => fireEvent.change(input('Find'), { target: { value: v } });
const setRepl = (v: string) => fireEvent.change(input('Replace with'), { target: { value: v } });
const status = () => screen.getByRole('search').querySelector('[role="status"]')!.textContent ?? '';

const scroll = vi.fn();
beforeEach(() => { Element.prototype.scrollIntoView = scroll; });
afterEach(() => {
  cleanup();
  scroll.mockReset();
  fake.api.get.mockReset();
  fake.api.patch.mockReset();
});

describe('findReplace logic', () => {
  it('finds in any script and honours match case', () => {
    const shown = rowsShown(rows(), COLUMNS, '');
    expect(findHits(rows(), COLUMNS, shown, findRegex('राजेश', false)!, '')).toEqual([{ row: 4, field: 'narration', count: 1 }]);
    expect(findHits(rows(), COLUMNS, shown, findRegex('રાજેશ', false)!, '')).toHaveLength(1);
    expect(findHits(rows(), COLUMNS, shown, findRegex('neft', false)!, '')).toHaveLength(3);
    expect(findHits(rows(), COLUMNS, shown, findRegex('neft', true)!, '')).toHaveLength(1);
    expect(findRegex('', false)).toBeNull();
  });

  it('treats the find text literally, not as a pattern', () => {
    const r = [{ narration: 'a.c / abc' }];
    const hits = findHits(r, [{ field: 'narration', header: 'N' }], [0], findRegex('a.c', false)!, '');
    expect(hits[0].count).toBe(1);
  });

  it('refuses a replacement that is not a number in a number column and keeps $ literal in text', () => {
    const shown = rowsShown(rows(), COLUMNS, '');
    const bad = planReplace(rows(), COLUMNS, findHits(rows(), COLUMNS, shown, findRegex('500', false)!, 'balance'), findRegex('500', false)!, 'x');
    expect(bad.changes).toEqual([]);
    expect(bad.refused).toBe(3);
    const text = planReplace(rows(), COLUMNS, findHits(rows(), COLUMNS, shown, findRegex('Rent', false)!, ''), findRegex('Rent', false)!, '$& Rs');
    expect(text.changes[0].to).toBe('राजेश के लिए $& Rs');
  });
});

describe('find and replace in the result editor', () => {
  it('counts matches, highlights the cells and Next scrolls to them', async () => {
    await open();
    setFind('neft');
    expect(status()).toMatch(/3 matches in 3 cells/);
    expect(cell('narration', 2).closest('td')!.className).toMatch(/find-hit/);
    expect(cell('narration', 1).closest('td')!.className).not.toMatch(/find-hit/);
    fireEvent.click(btn('Next'));
    expect(cell('narration', 2).closest('td')!.getAttribute('aria-current')).toBe('true');
    expect(cell('narration', 2).closest('td')!.className).toMatch(/find-cur/);
    expect(scroll).toHaveBeenCalled();
    expect(status()).toMatch(/Match 1 of 3: row 2, Narration/);
    fireEvent.click(btn('Previous'));
    expect(status()).toMatch(/Match 3 of 3: row 4/);
  });

  it('is keyboard operable: Enter in Find goes to the next match, Escape closes the panel', async () => {
    await open();
    setFind('neft');
    fireEvent.keyDown(input('Find'), { key: 'Enter' });
    fireEvent.keyDown(input('Find'), { key: 'Enter' });
    expect(status()).toMatch(/Match 2 of 3/);
    fireEvent.keyDown(input('Find'), { key: 'Enter', shiftKey: true });
    expect(status()).toMatch(/Match 1 of 3/);
    fireEvent.keyDown(input('Find'), { key: 'Escape' });
    expect(screen.queryByRole('search')).toBeNull();
    expect(screen.getByRole('button', { name: 'Find and replace' }).getAttribute('aria-expanded')).toBe('false');
  });

  it('match case and a single column narrow the matches', async () => {
    await open();
    setFind('neft');
    fireEvent.click(screen.getByRole('checkbox', { name: 'Match case' }));
    expect(status()).toMatch(/1 match in 1 cell/);
    fireEvent.click(screen.getByRole('checkbox', { name: 'Match case' }));
    fireEvent.change(screen.getByRole('combobox', { name: 'In' }), { target: { value: 'balance' } });
    expect(status()).toMatch(/No matches/);
  });

  it('Replace changes the current cell only, as an unsaved edit', async () => {
    await open();
    setFind('NEFT');
    setRepl('RTGS');
    fireEvent.click(btn('Replace'));
    expect(cell('narration', 2).value).toBe('RTGS / Patel & Co');
    expect(cell('narration', 3).value).toBe('NEFT / Shah Brothers');
    expect(screen.getByText('Unsaved changes')).toBeTruthy();
    expect(cell('narration', 2).closest('td')!.className).toMatch(/is-changed/);
    // moved on to the next match
    expect(status()).toMatch(/Match 1 of 2: row 3/);
  });

  it('Replace all changes every match and Undo restores them in one step', async () => {
    await open();
    setFind('neft');
    setRepl('RTGS');
    fireEvent.click(btn('Replace all'));
    expect(cell('narration', 2).value).toBe('RTGS / Patel & Co');
    expect(cell('narration', 3).value).toBe('RTGS / Shah Brothers');
    expect(cell('narration', 4).value).toBe('રાજેશ ટ્રેડર્સ / RTGS');
    expect(status()).toMatch(/Replaced 3 matches in 3 cells/);
    fireEvent.click(btn('Undo replace'));
    expect(cell('narration', 2).value).toBe('NEFT / Patel & Co');
    expect(cell('narration', 3).value).toBe('NEFT / Shah Brothers');
    expect(cell('narration', 4).value).toBe('રાજેશ ટ્રેડર્સ / neft');
    expect(screen.queryByText('Unsaved changes')).toBeNull();
    expect((btn('Undo replace') as HTMLButtonElement).disabled).toBe(true);
  });

  it('replaces Gujarati and Hindi text', async () => {
    await open();
    setFind('રાજેશ');
    setRepl('સુરેશ');
    fireEvent.click(btn('Replace all'));
    expect(cell('narration', 4).value).toBe('સુરેશ ટ્રેડર્સ / neft');
    setFind('राजेश');
    setRepl('सुरेश');
    fireEvent.click(btn('Replace all'));
    expect(cell('narration', 5).value).toBe('सुरेश के लिए Rent');
  });

  it('acts only on the rows shown by the search box and says so', async () => {
    await open();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'Shah' } });
    setFind('NEFT');
    setRepl('RTGS');
    expect(status()).toMatch(/1 match in 1 cell/);
    expect(screen.getByRole('search').textContent).toMatch(/Only the 1 of 5 rows shown by the search box are searched and changed/);
    fireEvent.click(btn('Replace all'));
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: '' } });
    expect(cell('narration', 2).value).toBe('NEFT / Patel & Co');
    expect(cell('narration', 3).value).toBe('RTGS / Shah Brothers');
  });

  it('refuses a result that is not a number and still replaces the valid ones', async () => {
    await open();
    setFind('500');
    setRepl('x');
    fireEvent.click(btn('Replace'));
    expect(cell('balance', 1).value).toBe('1,12,500.00');
    expect(status()).toMatch(/not a number/);
    expect(screen.queryByText('Unsaved changes')).toBeNull();
    fireEvent.click(btn('Replace all'));
    expect(status()).toMatch(/4 cells skipped.*not be a number/);
    expect(cell('balance', 1).value).toBe('1,12,500.00');
    // a valid result in a number column is stored as a number
    setFind('1,12,500.00');
    setRepl('1,12,600.00');
    fireEvent.click(btn('Replace all'));
    expect(cell('balance', 1).value).toBe('1,12,600.00');
  });

  it('goes through Save revision with the replaced rows', async () => {
    await open();
    fake.api.patch.mockResolvedValue({ ...result(), revision: 2, edited_by_user: true });
    setFind('NEFT');
    setRepl('RTGS');
    fireEvent.click(btn('Replace all'));
    fireEvent.click(btn('Save revision'));
    await screen.findByText(/revision 2, edited by you/i);
    const sent = fake.api.patch.mock.calls[0][1] as { rows: JobResult['rows'] };
    expect(sent.rows[1].narration).toBe('RTGS / Patel & Co');
    expect(sent.rows[2].narration).toBe('RTGS / Shah Brothers');
    expect(sent.rows[3].narration).toBe('રાજેશ ટ્રેડર્સ / RTGS'); // not match case, so lowercase "neft" too
    expect(sent.rows[0]).toEqual(rows()[0]);
  });

  it('does not search the document details', async () => {
    fake.api.get.mockResolvedValue(result(rows(), [{ label: 'Bank', value: 'UNIQUEWORD', place: 'before' }]));
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Narration, row 1' });
    fireEvent.click(btn('Find and replace'));
    setFind('UNIQUEWORD');
    expect(status()).toMatch(/No matches/);
  });

  it('read-only editor has Find but no Replace', async () => {
    fake.api.get.mockResolvedValue(result());
    function RO() { return <ResultEditor editor={useResultEditor('7')} readOnly />; }
    render(<RO />);
    await screen.findByText('Revision 1');
    fireEvent.click(btn('Find and replace'));
    const panel = screen.getByRole('search');
    expect(within(panel).queryByRole('button', { name: 'Replace all' })).toBeNull();
    expect(within(panel).getByRole('button', { name: 'Next' })).toBeTruthy();
  });
});
