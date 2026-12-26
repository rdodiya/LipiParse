'use client';

import { useMemo, useState } from 'react';
import { findHits, findRegex, planReplace, rowsShown, type Change } from '@/lib/findReplace';
import { formatMoney, type Cell, type JobResult } from '@/lib/results';

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** Find and replace over the rows the search box shows. Replacing goes through `edit` (unsaved edits, saved by the normal Save);
 * Undo puts back the last replace, all of it in one step, but only in cells nobody has edited since. */
export function useFindReplace({ rows, columns, filter, edit }: {
  rows: JobResult['rows'];
  columns: JobResult['columns'];
  filter: string;
  edit: (changes: { row: number; field: string; value: Cell }[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const [find, setFindText] = useState('');
  const [repl, setRepl] = useState('');
  const [field, setFieldRaw] = useState('');
  const [matchCase, setMatchCaseRaw] = useState(false);
  const [cur, setCur] = useState(-1);
  const [tick, setTick] = useState(0); // bumps on every move, so the grid scrolls even when the match stays the same cell
  const [note, setNote] = useState('');
  const [undo, setUndo] = useState<Change[] | null>(null);

  const re = useMemo(() => findRegex(find, matchCase), [find, matchCase]);
  const shown = useMemo(() => rowsShown(rows, columns, filter), [rows, columns, filter]);
  const hits = useMemo(() => (open && re ? findHits(rows, columns, shown, re, field) : []), [open, re, rows, columns, shown, field]);
  const total = hits.reduce((n, h) => n + h.count, 0);
  const at = hits.length && cur >= 0 ? cur % hits.length : -1;
  const current = at >= 0 ? { ...hits[at], tick } : null;
  const header = (f: string) => columns.find((c) => c.field === f)?.header ?? f;
  const where = (row: number, f: string) => `row ${row + 1}, ${header(f)}`;

  const reset = () => { setCur(-1); setNote(''); };
  const go = (delta: number) => {
    if (!hits.length) return;
    setCur(at < 0 ? (delta > 0 ? 0 : hits.length - 1) : (at + delta + hits.length) % hits.length);
    setTick((t) => t + 1);
    setNote('');
  };

  const replaceOne = () => {
    if (!re || !hits.length) return;
    const i = at < 0 ? 0 : at;
    const h = hits[i];
    const { changes, refused } = planReplace(rows, columns, [h], re, repl);
    setTick((t) => t + 1);
    if (refused) {
      setCur(i);
      setNote(`Nothing changed: the result is not a number (${where(h.row, h.field)}). Enter a number, for example 2,13,530.00`);
      return;
    }
    if (!changes.length) { setCur(i + 1); setNote(''); return; }
    edit(changes.map((c) => ({ row: c.row, field: c.field, value: c.to })));
    setUndo(changes);
    // The cell leaves the list when it no longer matches, so the same index is the next one; if it still matches, step past it.
    setCur(formatMoney(changes[0].to).match(re) ? i + 1 : i);
    setNote(`Replaced in ${where(h.row, h.field)}.`);
  };

  const replaceAll = () => {
    if (!re || !hits.length) return;
    const { changes, refused, count } = planReplace(rows, columns, hits, re, repl);
    if (changes.length) {
      edit(changes.map((c) => ({ row: c.row, field: c.field, value: c.to })));
      setUndo(changes);
    }
    setCur(-1);
    const skipped = refused ? ` ${plural(refused, 'cell', 'cells')} skipped because the result would not be a number.` : '';
    setNote(changes.length
      ? `Replaced ${plural(count, 'match', 'matches')} in ${plural(changes.length, 'cell', 'cells')}.${skipped} Undo restores all of it.`
      : `Nothing changed.${skipped}`);
  };

  const undoReplace = () => {
    if (!undo) return;
    const live = undo.filter((c) => rows[c.row]?.[c.field] === c.to);
    edit(live.map((c) => ({ row: c.row, field: c.field, value: c.from })));
    setUndo(null);
    setCur(-1);
    setNote(live.length === undo.length
      ? `Undid the last replace in ${plural(live.length, 'cell', 'cells')}.`
      : `Undid ${live.length} of ${undo.length} cells; the others were edited since.`);
  };

  const summary = !find ? 'Type a word to find.'
    : !hits.length ? 'No matches.'
    : `${plural(total, 'match', 'matches')} in ${plural(hits.length, 'cell', 'cells')}.${current ? ` Match ${at + 1} of ${hits.length}: ${where(current.row, current.field)}.` : ''}`;

  return {
    open, setOpen: (v: boolean) => { setOpen(v); if (!v) reset(); },
    find, setFind: (v: string) => { setFindText(v); reset(); },
    repl, setRepl,
    field, setField: (v: string) => { setFieldRaw(v); reset(); },
    matchCase, setMatchCase: (v: boolean) => { setMatchCaseRaw(v); reset(); },
    hits, current, summary, note, canUndo: !!undo,
    shownCount: shown.length, filtered: !!filter.trim(), rowCount: rows.length,
    next: () => go(1), prev: () => go(-1), replaceOne, replaceAll, undoReplace,
  };
}

export type FindReplaceState = ReturnType<typeof useFindReplace>;
