import type { Detail, JobResult } from '@/lib/results';

// Unsaved result edits that outlive an expired sign-in, so a 401 during Save does not throw typed work away.
// Memory only: this is financial data, so it is never written to localStorage or sessionStorage. It survives the
// in-app trip to the login page and back, not a reload or closing the tab (the page warns before those while a draft exists).
// Each draft remembers whose it is (the Google subject) and is only handed back to that user.
interface Draft { subject: string; base: number; rows: JobResult['rows']; details?: Detail[] }
const drafts = new Map<string, Draft>(); // by job id

export const keepDraft = (subject: string, jobId: string, base: number, rows: JobResult['rows'], details?: Detail[]) => void drafts.set(jobId, { subject, base, rows, details });
export const getDraft = (subject: string, jobId: string) => {
  const d = drafts.get(jobId);
  return d?.subject === subject ? d : undefined;
};
export const dropDraft = (jobId: string) => void drafts.delete(jobId);
export const hasDrafts = () => drafts.size > 0;
export const clearDrafts = () => drafts.clear();
/** A different user signed in: their predecessor's edits are gone for good. */
export const dropDraftsNotOf = (subject: string) => {
  for (const [id, d] of drafts) if (d.subject !== subject) drafts.delete(id);
};
