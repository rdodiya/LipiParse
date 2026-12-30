'use client';

import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { StateMark } from '@/components/Mark';
import { numericFields, rowsShown } from '@/lib/findReplace';
import { formatMoney, parseMoney, type Cell, type Check, type JobResult } from '@/lib/results';

export interface ResultGridProps {
  columns: JobResult['columns'];
  rows: JobResult['rows'];
  /** Live checks; when there are any, the first column carries a tick or ringed cross per row. */
  checks?: Check[];
  /** Last saved rows: a cell that differs is tinted as changed until the next save. */
  baseline?: JobResult['rows'];
  readOnly?: boolean;
  selectedRow?: number | null;
  onSelectRow?: (row: number) => void;
  onEdit?: (row: number, field: string, value: Cell) => void;
  /** Called with a message when a typed number is invalid and the cell reverts. */
  onInvalid?: (message: string) => void;
  /** Quick filter: rows whose cells contain this text (case-insensitive). */
  filter?: string;
  /** Cells with a find match, as `${row}:${field}`, tinted and ringed. */
  hits?: Set<string>;
  /** The match Next stopped at: scrolled into view and selected whenever `tick` changes. */
  current?: { row: number; field: string; tick: number } | null;
}

export const script = (s: string) => (/[\u0A80-\u0AFF]/.test(s) ? 'gu' : /[\u0900-\u097F]/.test(s) ? 'hi' : undefined);

/** The extracted rows as a ruled table (DESIGN.md "The data grid"). Plain inputs, so every cell is keyboard operable:
 * Tab moves, Enter commits, Escape abandons the typing, an invalid number reverts with a message. */
export default function ResultGrid({ columns, rows, checks = [], baseline, readOnly, selectedRow, onSelectRow, onEdit, onInvalid, filter = '', hits, current }: ResultGridProps) {
  const numeric = numericFields(columns, rows);
  const failing = new Map(checks.filter((c) => !c.ok && c.row !== undefined).map((c) => [c.row!, c.field ?? 'balance']));
  const marks = checks.length > 0;
  const shown = rowsShown(rows, columns, filter);
  const root = useRef<HTMLDivElement>(null);

  // Next/Previous: bring the matched cell into view (the grid scrolls, so does the page if it must) and select its row.
  useEffect(() => {
    if (!current) return;
    const tds = root.current?.querySelectorAll<HTMLElement>(`tr[data-row="${current.row}"] td`);
    const td = tds && Array.from(tds).find((t) => t.dataset.field === current.field);
    if (!td) return;
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    td.scrollIntoView?.({ behavior: reduce ? 'auto' : 'smooth', block: 'center', inline: 'nearest' });
    onSelectRow?.(current.row);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only a new move scrolls, not a re-render
  }, [current?.row, current?.field, current?.tick]);

  return (
    <div ref={root}>
      <table className="grid">
        <thead>
          <tr>
            {marks && <th className="c-mk" scope="col"><span className="sr-only">Check</span></th>}
            <th className="c-n" scope="col">#</th>
            {columns.map((c) => <th key={c.field} scope="col" className={numeric.has(c.field) ? 'num' : undefined}>{c.header}</th>)}
          </tr>
        </thead>
        <tbody>
          {shown.map((i) => {
            const r = rows[i];
            const failField = failing.get(i);
            const cls = [failField && 'is-fail', i === selectedRow && 'is-sel'].filter(Boolean).join(' ');
            return (
              <tr key={i} data-row={i} className={cls || undefined} onFocus={() => onSelectRow?.(i)} onClick={() => onSelectRow?.(i)}>
                {marks && <td className="c-mk"><StateMark ok={!failField} /></td>}
                <td className="c-n">{i + 1}</td>
                {columns.map((c) => {
                  const changed = !!baseline && baseline[i]?.[c.field] !== r[c.field];
                  const key = `${i}:${c.field}`;
                  const isCur = current?.row === i && current.field === c.field;
                  const tdCls = [numeric.has(c.field) && 'num', failField === c.field && 'cell-fail', changed && 'is-changed', hits?.has(key) && 'find-hit', isCur && 'find-cur'].filter(Boolean).join(' ');
                  const text = numeric.has(c.field) ? formatMoney(r[c.field]) : String(r[c.field] ?? '');
                  return (
                    <td key={c.field} data-field={c.field} className={tdCls || undefined} lang={script(text)} aria-current={isCur ? 'true' : undefined}>
                      {readOnly ? text : (
                        <CellInput
                          label={`${c.header}, row ${i + 1}`}
                          text={text}
                          numeric={numeric.has(c.field)}
                          onCommit={(t) => {
                            if (!numeric.has(c.field)) return onEdit?.(i, c.field, t.trim());
                            const v = parseMoney(t);
                            if (Number.isNaN(v)) return onInvalid?.('Enter a number, for example 2,13,530.00');
                            onEdit?.(i, c.field, v);
                          }}
                        />
                      )}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
      {shown.length === 0 && <p className="grid-empty">No rows match. Try another word, or clear the search.</p>}
    </div>
  );
}

/** Shows the saved value; while the user types it holds a draft, committed on Enter or leaving the cell. */
export function CellInput({ label, text, numeric, onCommit, lang }: { label: string; text: string; numeric: boolean; onCommit: (t: string) => void; lang?: string }) {
  const [draft, setDraft] = useState<string | null>(null);
  const commit = () => {
    if (draft !== null && draft !== text) onCommit(draft);
    setDraft(null); // shows the stored value: the formatted new one, or the old one if the number was invalid
  };
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') { e.preventDefault(); commit(); }
    if (e.key === 'Escape') setDraft(null);
  };
  return (
    <input
      aria-label={label}
      lang={lang}
      value={draft ?? text}
      inputMode={numeric ? 'decimal' : undefined}
      spellCheck={false}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={onKeyDown}
    />
  );
}
