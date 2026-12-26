import { useSyncExternalStore } from 'react';

// The job the user is working on, so the sidebar's "Current job" can link to it. Tab-scoped, ids only (no content).
const KEY = 'lp-current-job';
const EVENT = 'lp-current-job';

const read = (): string | null => {
  try { return sessionStorage.getItem(KEY); } catch { return null; }
};

export function setCurrentJob(id: string) {
  try { sessionStorage.setItem(KEY, id); } catch { /* storage blocked: the link stays disabled */ }
  window.dispatchEvent(new Event(EVENT));
}

export function clearCurrentJob() {
  try { sessionStorage.removeItem(KEY); } catch { /* storage blocked: nothing was kept */ }
  window.dispatchEvent(new Event(EVENT));
}

/** null on the server and first client render, then the stored id. */
export const useCurrentJob = () =>
  useSyncExternalStore(
    (cb) => { window.addEventListener(EVENT, cb); return () => window.removeEventListener(EVENT, cb); },
    read,
    () => null,
  );
