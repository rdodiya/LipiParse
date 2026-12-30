import type { Api } from '@/lib/api';

/** One check on the extracted data. `row` is a 0-based row index; `field` names the cell to ring (default `balance`). */
export interface Check { id: string; ok: boolean; message: string; row?: number; field?: string }
export type Cell = string | number | null;
/** A label and value read from the document outside the table, with its place relative to the table (as in the Excel file). */
export interface Detail { label: string; value: string; place: 'before' | 'after' }
export interface JobResult {
  revision: number;
  edited_by_user: boolean;
  columns: { field: string; header: string }[];
  rows: Record<string, Cell>[];
  checks: Check[];
  /** Absent on results made before details existed. */
  details?: Detail[];
}

/** Latest revision, or a given one (revision 1 is the OCR output and is never overwritten). */
export const getResult = (api: Api, jobId: string, revision?: number) =>
  api.get<JobResult>(`/jobs/${encodeURIComponent(jobId)}/result`, revision ? { revision: String(revision) } : undefined);

/** Saves rows as a new revision on top of `baseRevision`. `details` replaces the document details; leave it out to keep the stored ones.
 * A newer revision on the server rejects with ApiError 409 `stale_revision`. */
export const saveEdit = (api: Api, jobId: string, baseRevision: number, rows: JobResult['rows'], details?: Detail[]) =>
  api.patch<JobResult>(`/jobs/${encodeURIComponent(jobId)}/result`, { base_revision: baseRevision, rows, ...(details && { details }) });

const inr = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
/** Indian grouping, two decimals: 213530 -> "2,13,530.00". Empty for null or blank. */
export const formatMoney = (v: Cell) => (v === null || v === '' ? '' : typeof v === 'number' ? inr.format(v) : v);

/** "2,13,530.00" -> 213530; blank -> null; anything that is not a number with at most two decimals -> NaN. */
export function parseMoney(text: string): number | null {
  const s = text.replace(/[,\s₹]/g, '');
  if (s === '') return null;
  return /^-?\d+(\.\d{1,2})?$/.test(s) ? Number(s) : NaN;
}

/** The debit, credit and balance columns: the ones whose name holds that word, in any casing ("Debit Amt.", "CLOSING BALANCE").
 * Null unless each word names exactly one column and no column names two of them. */
export function balanceColumns(columns: JobResult['columns']) {
  const found: Record<'debit' | 'credit' | 'balance', string[]> = { debit: [], credit: [], balance: [] };
  for (const c of columns) {
    const words = (['debit', 'credit', 'balance'] as const).filter((w) => `${c.field} ${c.header}`.toLowerCase().includes(w));
    if (words.length > 1) return null;
    if (words.length) found[words[0]].push(c.field);
  }
  return found.debit.length === 1 && found.credit.length === 1 && found.balance.length === 1
    ? { debit: found.debit[0], credit: found.credit[0], balance: found.balance[0] }
    : null;
}
export const hasBalance = (columns: JobResult['columns']) => balanceColumns(columns) !== null;

// "2,13,530.00" (lakh), "1,250.50" (thousands) or "1250.5": at most two decimals, grouping either way but not mixed.
const GROUPED = /^(\d+|\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})*,\d{3})(\.\d{1,2})?$/;
// "12,50", "1.250,00": a comma where the decimals would be.
const COMMA_DECIMAL = /,\d{1,2}$|\.\d{3},/;

/** "48,750.00 CR", "(1,000.00)", "-$5", 12.5 -> a signed number (DR, minus and parentheses make it negative); anything not
 * certain -> null. "comma" means the text looks like a comma-decimal figure. */
function read(cell: Cell): number | null | 'comma' {
  if (typeof cell === 'number') return Number.isFinite(cell) ? cell : null;
  let s = (cell ?? '').replace(/[₹$£€]|\bRs\.?|\bINR\b/gi, '').replace(/\u2212/g, '-').trim();
  const sfx = /\s*(cr|dr)\.?$/i.exec(s);
  if (sfx) s = s.slice(0, sfx.index).trim();
  let marks = sfx?.[1].toLowerCase() === 'dr' ? 1 : 0;
  if (/^\(.*\)$/.test(s)) { s = s.slice(1, -1).trim(); marks++; }
  if (s.startsWith('-')) { s = s.slice(1).trim(); marks++; }
  if (COMMA_DECIMAL.test(s)) return 'comma';
  if (!GROUPED.test(s) || marks > 1 || (marks && sfx && sfx[1].toLowerCase() === 'cr')) return null;
  const n = Number(s.replace(/,/g, ''));
  return marks ? -n : n;
}
// A debit or credit cell: "-" or empty is zero; the sign is dropped, a suffix of the other kind is unreadable.
const flow = (cell: Cell, other: 'cr' | 'dr') => {
  if (cell == null || /^[-\u2013\u2014]?$/.test(String(cell).trim())) return 0;
  if (typeof cell === 'string' && new RegExp(`${other}\\.?$`, 'i').test(cell.trim())) return null;
  const n = read(cell);
  return typeof n === 'number' ? Math.abs(n) : n;
};
const cents = (n: number) => Math.round(n * 100);

/** Running balance: each balance is the earlier balance, minus debit, plus credit. A hint for the editor, never a verdict:
 * a row whose three figures cannot be read with certainty is skipped (and the row after it, which depends on it), the checks
 * are empty unless the three columns are unambiguous, nothing is shown for a comma-decimal statement, and the order of the
 * rows (oldest or newest first) is detected from which direction agrees; if neither clearly does, nothing is shown.
 * ponytail: the API gives no opening balance, so the first row in time order is not checked. */
export function runChecks(rows: JobResult['rows'], columns: JobResult['columns']): Check[] {
  const f = balanceColumns(columns);
  if (!f) return [];
  const raw = rows.map((r) => [read(r[f.balance]), flow(r[f.debit], 'cr'), flow(r[f.credit], 'dr')] as const);
  if (raw.some((t) => t.some((v) => v === 'comma'))) return [];
  const lines = raw.map(([b, d, c]) => (typeof b === 'number' && typeof d === 'number' && typeof c === 'number' ? { b, d, c } : null));

  // Walks in time order. After a mismatch the next row may agree with either the balance as read or the expected one,
  // so one misread balance is flagged once, not twice.
  const walk = (seq: typeof lines) => {
    const bad: { k: number; got: number; expected: number }[] = [];
    let eligible = 0, prev: number | null = null, alt: number | null = null;
    seq.forEach((l, k) => {
      if (l && prev !== null) {
        eligible++;
        const expected = (p: number) => (cents(p) - cents(l.d) + cents(l.c)) / 100;
        const hit = [prev, alt].some((p) => p !== null && cents(expected(p)) === cents(l.b));
        if (!hit) bad.push({ k, got: l.b, expected: expected(prev) });
        alt = hit ? null : expected(prev);
      } else alt = null;
      prev = l ? l.b : null;
    });
    return { eligible, bad, ok: eligible - bad.length };
  };
  const fwd = walk(lines);
  const rev = walk([...lines].reverse());
  const oldestFirst = fwd.ok >= rev.ok;
  const w = oldestFirst ? fwd : rev;
  if (fwd.ok === rev.ok || w.eligible === 0 || w.ok * 2 < w.eligible) return [];

  const checks: Check[] = w.bad
    .map(({ k, got, expected }) => ({ row: oldestFirst ? k : rows.length - 1 - k, got, expected }))
    .sort((a, b) => a.row - b.row)
    .map(({ row, got, expected }) => ({
      id: `balance-${row + 1}`, ok: false, row, field: f.balance,
      message: `Row ${row + 1}: balance does not match. Read ${formatMoney(got)}. The earlier balance, minus debit, plus credit gives ${formatMoney(expected)}.`,
    }));
  checks.push({ id: 'running-balance', ok: !checks.length, message: `Running balance. ${w.ok} of ${w.eligible} readable rows agree with the earlier balance.` });
  return checks;
}
