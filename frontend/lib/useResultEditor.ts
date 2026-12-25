'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { getResult, hasBalance, runChecks, saveEdit, type Cell, type JobResult } from '@/lib/results';

export interface Revision { n: number; label: string }

/** State for one job's extracted data: the saved revision, the user's draft rows, live checks, save, revert and conflicts.
 * The draft is only replaced by a successful save or an explicit reload, so a stale-revision conflict never drops typed edits. */
export function useResultEditor(jobId: string | null) {
  const { api } = useAuth();
  const [saved, setSaved] = useState<JobResult | null>(null);
  const [rows, setRows] = useState<JobResult['rows']>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [conflict, setConflict] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [labels, setLabels] = useState<Record<number, string>>({});
  // The text outlives `on`, so the toast fades out with its words still in it.
  const [toast, setToast] = useState({ text: '', on: false });
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const notify = useCallback((text: string) => {
    setToast({ text, on: true });
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setToast((t) => ({ ...t, on: false })), 2800);
  }, []);
  useEffect(() => () => clearTimeout(timer.current), []);

  const reload = useCallback(async () => {
    if (!jobId) return;
    setLoadError(null);
    try {
      const r = await getResult(api, jobId);
      setSaved(r);
      setRows(r.rows);
      setConflict(null);
    } catch (e) {
      setLoadError(e instanceof ApiError ? e.message : 'The extracted data could not be loaded.');
    }
  }, [api, jobId]);
  useEffect(() => { void reload(); }, [reload]);

  const dirty = useMemo(() => !!saved && JSON.stringify(rows) !== JSON.stringify(saved.rows), [rows, saved]);
  const checks = useMemo(() => (saved && hasBalance(saved.columns) ? runChecks(rows, saved.columns) : saved?.checks ?? []), [rows, saved]);

  const edit = useCallback((row: number, field: string, value: Cell) => {
    setRows((cur) => (cur[row]?.[field] === value ? cur : cur.map((r, i) => (i === row ? { ...r, [field]: value } : r))));
  }, []);

  /** Several cells in one state change (find and replace, its undo), so they are one undo step and one render. */
  const editMany = useCallback((changes: { row: number; field: string; value: Cell }[]) => {
    const byRow = new Map<number, Record<string, Cell>>();
    for (const c of changes) byRow.set(c.row, { ...byRow.get(c.row), [c.field]: c.value });
    if (byRow.size) setRows((cur) => cur.map((r, i) => (byRow.has(i) ? { ...r, ...byRow.get(i) } : r)));
  }, []);

  /** Saves `next` on top of `base`. Returns true on success; a 409 keeps the draft and raises the conflict choice. */
  async function commit(base: number, next: JobResult['rows'], label: string, done: (rev: number) => string) {
    if (!jobId) return false;
    setBusy(true);
    try {
      const r = await saveEdit(api, jobId, base, next);
      setSaved(r);
      // Typing that happened while the request was out stays in the draft.
      setRows((cur) => (cur === rows ? r.rows : cur));
      setLabels((l) => ({ ...l, [r.revision]: label }));
      setConflict(null);
      notify(done(r.revision));
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.code === 'stale_revision') setConflict(e.message);
      else notify(e instanceof ApiError ? `${e.message} Your changes are kept here; try saving again.` : 'Saving failed. Your changes are kept here; try saving again.');
      return false;
    } finally {
      setBusy(false);
    }
  }

  const save = async () => {
    if (!saved) return false;
    if (!dirty) { notify('No changes to save'); return true; }
    return commit(saved.revision, rows, 'Edited by you', (n) => `Saved as revision ${n}`);
  };

  /** Saves the draft on top of whatever the newest revision is now (the other tab's revision stays in the history). */
  const saveOverLatest = async () => {
    if (!jobId) return false;
    try {
      const latest = await getResult(api, jobId);
      return commit(latest.revision, rows, 'Edited by you', (n) => `Saved as revision ${n}`);
    } catch (e) {
      notify(e instanceof ApiError ? e.message : 'The newest revision could not be loaded. Try again.');
      return false;
    }
  };

  /** Loads revision 1 (the OCR output) and saves it as a new revision; revision 1 itself is never overwritten. */
  const revert = async () => {
    if (!jobId || !saved) return false;
    if (dirty && !window.confirm('Discard your unsaved changes and restore the original OCR output?')) return false;
    try {
      const original = await getResult(api, jobId, 1);
      return await commit(saved.revision, original.rows, 'Restored original OCR output', (n) => `Original restored as revision ${n}`);
    } catch (e) {
      notify(e instanceof ApiError ? e.message : 'The original could not be loaded. Try again.');
      return false;
    }
  };

  const revisions: Revision[] = saved
    ? Array.from({ length: saved.revision }, (_, i) => saved.revision - i).map((n) => ({
        n,
        label: labels[n] ?? (n === 1 ? 'Original OCR output' : 'Edited by you'),
      }))
    : [];

  return { result: saved, rows, checks, dirty, busy, loadError, conflict, revisions, toast, edit, editMany, save, saveOverLatest, revert, reload, notify };
}

export type ResultEditorState = ReturnType<typeof useResultEditor>;
