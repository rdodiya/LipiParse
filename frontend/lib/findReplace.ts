import { formatMoney, parseMoney, type Cell, type JobResult } from '@/lib/results';

type Rows = JobResult['rows'];
type Columns = JobResult['columns'];

/** One cell with at least one match; `count` is how many times the text occurs in it. */
export interface Hit { row: number; field: string; count: number }
/** A cell to change, with the value it had (`from`) and the value it gets (`to`). */
export interface Change { row: number; field: string; from: Cell; to: Cell }

/** Columns the grid treats as numbers: some row holds a number there. */
export const numericFields = (columns: Columns, rows: Rows) =>
  new Set(columns.filter((c) => rows.some((r) => typeof r[c.field] === 'number')).map((c) => c.field));

/** Indexes of the rows the search box shows: those with a cell containing the text (case-insensitive). All rows when it is empty. */
export function rowsShown(rows: Rows, columns: Columns, filter: string) {
  const q = filter.trim().toLowerCase();
  return rows.map((_, i) => i).filter((i) => !q || columns.some((c) => formatMoney(rows[i][c.field]).toLowerCase().includes(q)));
}

/** The find text as a literal (never a pattern), global; null when empty. Unicode-aware, so Gujarati and Devanagari work. */
export const findRegex = (find: string, matchCase: boolean) =>
  find ? new RegExp(find.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), matchCase ? 'gu' : 'giu') : null;

/** Cells with a match among the rows in `shown`, in reading order. `field` '' means every column. Matches the text the grid shows. */
export function findHits(rows: Rows, columns: Columns, shown: number[], re: RegExp, field: string): Hit[] {
  const out: Hit[] = [];
  for (const row of shown) {
    for (const c of columns) {
      if (field && c.field !== field) continue;
      const m = formatMoney(rows[row][c.field]).match(re);
      if (m) out.push({ row, field: c.field, count: m.length });
    }
  }
  return out;
}

/** What replacing in `hits` would change. A number column must stay a number (same rule as typing in the cell): a cell whose result
 * is not one is counted in `refused` and left alone. `count` is the matches replaced. */
export function planReplace(rows: Rows, columns: Columns, hits: Hit[], re: RegExp, repl: string) {
  const num = numericFields(columns, rows);
  const changes: Change[] = [];
  let refused = 0, count = 0;
  for (const h of hits) {
    const from = rows[h.row][h.field];
    const next = formatMoney(from).replace(re, () => repl); // a function, so "$&" in the replacement stays literal
    let to: Cell;
    if (num.has(h.field)) {
      to = parseMoney(next);
      if (Number.isNaN(to)) { refused++; continue; }
    } else to = next.trim();
    if (to === from) continue;
    changes.push({ row: h.row, field: h.field, from, to });
    count += h.count;
  }
  return { changes, refused, count };
}
