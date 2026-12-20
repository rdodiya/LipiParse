'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { jobHref, statusText } from '@/components/JobStatus';
import Mark from '@/components/Mark';
import PartyPicker, { useParties } from '@/components/PartyPicker';
import { date } from '@/components/RecentJobs';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useConfig } from '@/lib/configContext';
import { saveBlob } from '@/lib/download';
import { isActive, type Job } from '@/lib/useJobPoll';

/** `row` is null when only the job's name matched. */
interface Hit { job_id: string; job_name: string; row: number | null; text: string }

const DEBOUNCE_MS = 300;
const lang = (s: string) => (/[઀-૿]/.test(s) ? 'gu' : /[ऀ-ॿ]/.test(s) ? 'hi' : undefined);

/** The value after it has stopped changing for `ms`: one search request per pause, not per keystroke. */
function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

/** The matched word is marked (underline and weight, not colour alone). */
function Snippet({ text, term }: { text: string; term: string }) {
  const i = text.toLowerCase().indexOf(term.toLowerCase());
  if (i < 0) return <>{text}</>;
  return <>{text.slice(0, i)}<mark>{text.slice(i, i + term.length)}</mark>{text.slice(i + term.length)}</>;
}

export default function HistoryPage() {
  const { api } = useAuth();
  const drive = !!useConfig()?.drive;
  const queryClient = useQueryClient();
  const [partyId, setPartyId] = useState('');
  const [q, setQ] = useState('');
  const term = useDebounced(q.trim(), DEBOUNCE_MS);
  const [confirming, setConfirming] = useState<string | null>(null); // job id waiting for "Yes, delete"
  const [actionError, setActionError] = useState<string | null>(null);

  const { data: parties } = useParties();
  const partyName = (id?: string) => (id ? parties?.find((p) => p.id === id)?.name : undefined);

  const jobs = useQuery<Job[], ApiError>({
    queryKey: ['jobs', { party: partyId }],
    queryFn: () => api.get<Job[]>('/jobs', partyId ? { party_id: partyId } : undefined),
    retry: false,
    refetchInterval: (query) => (query.state.data?.some(isActive) ? 3000 : false),
  });
  const search = useQuery<Hit[], ApiError>({
    queryKey: ['search', term],
    queryFn: () => api.get<Hit[]>('/search', { q: term }),
    enabled: term !== '',
    retry: false,
  });

  const jobParty = (jobId: string) => jobs.data?.find((j) => j.id === jobId)?.party_id;
  // With a party chosen, only hits from that party's jobs are shown.
  const hits = search.data?.filter((h) => !partyId || jobParty(h.job_id) === partyId);

  async function act(run: () => Promise<void>, failure: string) {
    setActionError(null);
    try {
      await run();
    } catch (e) {
      setActionError(`${failure} ${e instanceof ApiError ? e.message : ''} Try again.`.replace('  ', ' '));
    }
  }
  const download = (j: Job) =>
    act(async () => saveBlob(await api.blob(`/jobs/${encodeURIComponent(j.id)}/file`), j.name ?? `job-${j.id}`), `${j.name ?? 'The file'} could not be downloaded.`);
  const remove = (j: Job) =>
    act(async () => {
      await api.del(`/jobs/${encodeURIComponent(j.id)}`);
      setConfirming(null);
      await queryClient.invalidateQueries({ queryKey: ['jobs'] });
    }, `${j.name ?? 'The job'} could not be deleted.`);
  const retryDrive = (j: Job) =>
    act(async () => {
      await api.post(`/jobs/${encodeURIComponent(j.id)}/drive/retry`);
      await queryClient.invalidateQueries({ queryKey: ['jobs'] });
    }, `${j.name ?? 'The file'} could not be sent to Google Drive again.`);

  const searching = q.trim() !== '';

  return (
    <>
      <h1 className="view-title">History and search</h1>
      <div className="pane hist-controls">
        <label className="search">
          <svg className="i" viewBox="0 0 16 16" aria-hidden="true">
            <path d="M10.5 10.5L14 14M11.5 7a4.5 4.5 0 11-9 0 4.5 4.5 0 019 0z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <input type="search" aria-label="Search inside your documents" placeholder="Search inside your documents" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <PartyPicker value={partyId} onChange={setPartyId} noneLabel="All parties" canCreate={false} />
      </div>

      {actionError && <p className="msg-fail hist-note" role="alert"><Mark kind="fail" />{actionError}</p>}

      {searching ? (
        <section aria-label="Search results">
          {(term !== q.trim() || search.isFetching) && !search.data ? (
            <p className="empty muted" role="status">Searching</p>
          ) : search.error ? (
            <div className="empty" role="alert">
              <p><Mark kind="fail" />Search could not run. {search.error.message}</p>
              <button type="button" className="btn" onClick={() => void search.refetch()}>Try again</button>
            </div>
          ) : hits && hits.length === 0 ? (
            <p className="empty">No document contains &ldquo;{term}&rdquo;. Try another word, or check the spelling and the party you chose.</p>
          ) : (
            <ul className="hits">
              {hits?.map((h) => (
                <li key={`${h.job_id}-${h.row}`}>
                  <Link className="strong" href={jobHref(h.job_id)} lang={lang(h.job_name)}>{h.job_name}</Link>
                  <span className="muted small"> {partyName(jobParty(h.job_id)) ?? 'No party'}, {h.row === null ? 'Job name' : `row ${h.row + 1}`}</span>
                  <p lang={lang(h.text)}><Snippet text={h.text} term={term} /></p>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : jobs.error ? (
        <div className="empty" role="alert">
          <p><Mark kind="fail" />History could not be loaded. {jobs.error.message}</p>
          <button type="button" className="btn" onClick={() => void jobs.refetch()}>Try again</button>
        </div>
      ) : !jobs.data ? (
        <p className="empty muted">Loading</p>
      ) : jobs.data.length === 0 ? (
        <p className="empty">
          {partyId ? 'No jobs for this party yet. Choose All parties, or ' : 'No jobs here yet. '}
          <Link className="strong" href="/workspace/">Upload</Link> a file and it will appear here.
        </p>
      ) : (
        <div className="grid-wrap">
          <table className="plain jobs hist">
            <thead>
              <tr>
                <th>File</th><th>Party</th><th>Date</th><th>Status</th>
                {drive && <th>Drive</th>}
                <th><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {jobs.data.map((j) => {
                const name = j.name ?? `Job ${j.id}`;
                return (
                  <tr key={j.id}>
                    <td>
                      <Link href={jobHref(j.id)} lang={lang(name)}>{name}</Link>
                      {j.edited_by_user && <> <span className="rev-pill">Edited by you</span></>}
                    </td>
                    <td>{partyName(j.party_id) ?? <span className="muted">No party</span>}</td>
                    <td>{date(j.created_at)}</td>
                    <td>
                      {j.status === 'done' && <Mark kind="ok" />}
                      {j.status === 'failed' && <Mark kind="fail" />}
                      {statusText(j.status)}
                    </td>
                    {drive && (
                      <td>
                        {j.drive_status === 'done' && <><Mark kind="ok" />Saved</>}
                        {j.drive_status === 'pending' && 'Saving'}
                        {j.drive_status === 'failed' && (
                          <>
                            <Mark kind="fail" />Failed to save{' '}
                            <button type="button" className="link-quiet" aria-label={`Retry saving ${name} to Google Drive`} onClick={() => void retryDrive(j)}>Retry</button>
                          </>
                        )}
                        {!j.drive_status && <span className="muted">Off</span>}
                      </td>
                    )}
                    <td className="row-acts">
                      {confirming === j.id ? (
                        <>
                          <span className="small">Delete {name}? This cannot be undone.</span>
                          <button type="button" className="link-quiet" onClick={() => void remove(j)}>Yes, delete {name}</button>
                          <button type="button" className="link-quiet" onClick={() => setConfirming(null)}>Keep it</button>
                        </>
                      ) : (
                        <>
                          <Link href={jobHref(j.id)} aria-label={`Preview ${name}`}>Preview</Link>
                          <button type="button" className="link-quiet" aria-label={`Download ${name}`} onClick={() => void download(j)}>Download</button>
                          <button type="button" className="link-quiet" aria-label={`Delete ${name}`} onClick={() => setConfirming(j.id)}>Delete</button>
                        </>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
