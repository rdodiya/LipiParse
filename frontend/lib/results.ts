import type { Api } from '@/lib/api';

/** One check on the extracted data. `row` is a 0-based row index; `field` names the cell to ring (default `balance`). */
export interface Check { id: string; ok: boolean; message: string; row?: number; field?: string }
export type Cell = string | number | null;
export interface JobResult {
  revision: number;
  edited_by_user: boolean;
  columns: { field: string; header: string }[];
  rows: Record<string, Cell>[];
  checks: Check[];
}

/** Latest revision, or a given one (revision 1 is the OCR output and is never overwritten). */
export const getResult = (api: Api, jobId: string, revision?: number) =>
  api.get<JobResult>(`/jobs/${encodeURIComponent(jobId)}/result`, revision ? { revision: String(revision) } : undefined);

/** Saves rows as a new revision on top of `baseRevision`. A newer revision on the server rejects with ApiError 409 `stale_revision`. */
export const saveEdit = (api: Api, jobId: string, baseRevision: number, rows: JobResult['rows']) =>
  api.patch<JobResult>(`/jobs/${encodeURIComponent(jobId)}/result`, { base_revision: baseRevision, rows });

const inr = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
/** Indian grouping, two decimals: 213530 -> "2,13,530.00". Empty for null or blank. */
export const formatMoney = (v: Cell) => (v === null || v === '' ? '' : typeof v === 'number' ? inr.format(v) : v);

/** "2,13,530.00" -> 213530; blank -> null; anything that is not a number with at most two decimals -> NaN. */
export function parseMoney(text: string): number | null {
  const s = text.replace(/[,\s₹]/g, '');
  if (s === '') return null;
  return /^-?\d+(\.\d{1,2})?$/.test(s) ? Number(s) : NaN;
}

const num = (v: Cell) => Number(v) || 0;
export const hasBalance = (columns: JobResult['columns']) => ['debit', 'credit', 'balance'].every((f) => columns.some((c) => c.field === f));

/** Running balance, as in prototype/app.js: each balance equals previous balance, minus debit, plus credit.
 * ponytail: the API gives no opening balance, so it is inferred from row 1 (row 1 always agrees). Use the
 * statement's opening balance once the core returns it. */
export function runChecks(rows: JobResult['rows']): Check[] {
  const checks: Check[] = [];
  let prev = rows.length ? num(rows[0].balance) + num(rows[0].debit) - num(rows[0].credit) : 0;
  rows.forEach((r, i) => {
    const expected = Math.round((prev - num(r.debit) + num(r.credit)) * 100) / 100;
    const ok = Math.abs(num(r.balance) - expected) < 0.005;
    if (!ok) {
      checks.push({
        id: `balance-${i + 1}`, ok, row: i, field: 'balance',
        message: `Row ${i + 1}: balance does not match. Read ${formatMoney(num(r.balance))}. Previous balance, minus debit, plus credit gives ${formatMoney(expected)}.`,
      });
    }
    prev = ok ? num(r.balance) : expected;
  });
  const good = rows.length - checks.length;
  checks.push({ id: 'running-balance', ok: checks.length === 0, message: `Running balance. ${good} of ${rows.length} rows agree with the previous balance.` });
  return checks;
}
