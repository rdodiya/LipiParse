'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { dropDraft, getDraft, keepDraft } from '@/lib/drafts';
import { getResult, hasBalance, runChecks, saveEdit, type Cell, type Detail, type JobResult } from '@/lib/results';

export interface Revision { n: number; label: string }

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** State for one job's extracted data: the saved revision, the user's draft rows and details, live checks, save, revert and conflicts.
 * The draft is only replaced by a successful save or an explicit reload, so a stale-revision conflict never drops typed edits. */
export function useResultEditor(jobId: string | null) {
  const { api, subject } = useAuth();
  const [saved, setSaved] = useState<JobResult | null>(null);
  const [rows, setRows] = useState<JobResult['rows']>([]);
  const [details, setDetails] = useState<Detail[]>([]);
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

  // One action at a time: while a save, revert, reload or load is out, a second one is ignored (a double click would
  // save twice and show a false conflict; a reload mid-save would mix two drafts).
  const working = useRef(false);
  async function exclusive<T>(fn: () => Promise<T>, whenBusy: T): Promise<T> {
    if (working.current) return whenBusy;
    working.current = true;
    setBusy(true);
    try {
      return await fn();
    } finally {
      working.current = false;
      setBusy(false);
    }
  }

  /** `restore`: the first load of this page gives back edits kept through an expired sign-in (same user only). A reload on purpose does not. */
  const load = useCallback((restore: boolean) => {
    if (!jobId) return Promise.resolve();
    return exclusive(async () => {
      setLoadError(null);
      try {
        const r = await getResult(api, jobId);
        const draft = restore && subject ? getDraft(subject, jobId) : undefined;
        setSaved(r);
        setRows(draft ? draft.rows : r.rows);
        setDetails(draft ? draft.details ?? r.details ?? [] : r.details ?? []);
        // The result moved on while the edits were away: let the user choose instead of overwriting it.
        setConflict(draft && draft.base !== r.revision ? 'A newer revision was saved while you were signed out.' : null);
      } catch (e) {
        setLoadError(e instanceof ApiError ? e.message : 'The extracted data could not be loaded.');
      }
    }, undefined);
  }, [api, jobId, subject]); // `exclusive` only touches a ref and state setters, so it is safe to leave out
  useEffect(() => { void load(true); }, [load]);
  const reload = useCallback(() => load(false), [load]);

  const detailsDirty = useMemo(() => !!saved && !same(details, saved.details ?? []), [details, saved]);
  const dirty = useMemo(() => !!saved && (!same(rows, saved.rows) || detailsDirty), [rows, saved, detailsDirty]);

  // Unsaved edits are kept (in memory, see lib/drafts) for as long as they exist, so a 401 that unmounts the page loses nothing.
  useEffect(() => {
    if (!saved || !jobId || !subject) return;
    // While the conflict from a restore stands, the draft keeps the revision it was written on, so leaving and coming back still shows it.
    if (dirty) keepDraft(subject, jobId, conflict ? getDraft(subject, jobId)?.base ?? saved.revision : saved.revision, rows, details);
    else dropDraft(jobId);
  }, [dirty, rows, details, saved, jobId, subject, conflict]);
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

  const editDetail = useCallback((i: number, field: 'label' | 'value', text: string) => {
    setDetails((cur) => (cur[i]?.[field] === text ? cur : cur.map((d, k) => (k === i ? { ...d, [field]: text } : d))));
  }, []);
  const addDetail = useCallback((place: Detail['place']) => setDetails((cur) => [...cur, { label: '', value: '', place }]), []);
  const removeDetail = useCallback((i: number) => setDetails((cur) => cur.filter((_, k) => k !== i)), []);

  /** Saves `next` on top of `base` (call it inside `exclusive`). `nextDetails` goes along only when it differs from the draft's base
   * (`saved.details`), so a rows-only edit never overwrites details someone else changed. Returns true on success; a 409 keeps the
   * draft and raises the conflict choice. */
  async function commit(base: number, next: JobResult['rows'], nextDetails: Detail[], label: string, done: (rev: number) => string) {
    if (!jobId) return false;
    try {
      const r = await saveEdit(api, jobId, base, next, same(nextDetails, saved?.details ?? []) ? undefined : nextDetails);
      setSaved(r);
      // Typing that happened while the request was out stays in the draft.
      setRows((cur) => (cur === rows ? r.rows : cur));
      setDetails((cur) => (cur === details ? r.details ?? [] : cur));
      setLabels((l) => ({ ...l, [r.revision]: label }));
      setConflict(null);
      notify(done(r.revision));
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.code === 'stale_revision') setConflict(e.message);
      // The page is about to close (sign-in expired), but lib/drafts holds the edits for the same user's next sign-in.
      else if (e instanceof ApiError && e.status === 401) notify('Your sign-in expired. Sign in again and your unsaved edits will be here.');
      else notify(e instanceof ApiError ? `${e.message} Your changes are kept here; try saving again.` : 'Saving failed. Your changes are kept here; try saving again.');
      return false;
    }
  }

  const save = () => exclusive(async () => {
    if (!saved) return false;
    if (!dirty) { notify('No changes to save'); return true; }
    return commit(saved.revision, rows, details, 'Edited by you', (n) => `Saved as revision ${n}`);
  }, false);

  /** Saves the draft on top of whatever the newest revision is now (the other tab's revision stays in the history). */
  const saveOverLatest = () => exclusive(async () => {
    if (!jobId) return false;
    try {
      const latest = await getResult(api, jobId);
      return await commit(latest.revision, rows, details, 'Edited by you', (n) => `Saved as revision ${n}`);
    } catch (e) {
      notify(e instanceof ApiError ? e.message : 'The newest revision could not be loaded. Try again.');
      return false;
    }
  }, false);

  /** Loads revision 1 (the OCR output) and saves it as a new revision; revision 1 itself is never overwritten. */
  const revert = () => exclusive(async () => {
    if (!jobId || !saved) return false;
    if (dirty && !window.confirm('Discard your unsaved changes and restore the original OCR output?')) return false;
    try {
      const original = await getResult(api, jobId, 1);
      return await commit(saved.revision, original.rows, original.details ?? [], 'Restored original OCR output', (n) => `Original restored as revision ${n}`);
    } catch (e) {
      notify(e instanceof ApiError ? e.message : 'The original could not be loaded. Try again.');
      return false;
    }
  }, false);

  const revisions: Revision[] = saved
    ? Array.from({ length: saved.revision }, (_, i) => saved.revision - i).map((n) => ({
        n,
        label: labels[n] ?? (n === 1 ? 'Original OCR output' : 'Edited by you'),
      }))
    : [];

  return { result: saved, rows, details, checks, dirty, busy, loadError, conflict, revisions, toast, edit, editMany, editDetail, addDetail, removeDetail, save, saveOverLatest, revert, reload, notify };
}

export type ResultEditorState = ReturnType<typeof useResultEditor>;
