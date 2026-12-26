'use client';

import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useRef, useState, type CSSProperties } from 'react';
import FilePreview from '@/components/FilePreview';
import Icon from '@/components/Icon';
import JobStatus from '@/components/JobStatus';
import { useScreen } from '@/components/RequireScreen';
import ResultEditor from '@/components/ResultEditor';
import SaveTemplate from '@/components/SaveTemplate';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { saveBlob } from '@/lib/download';
import { useJobPoll, type Job } from '@/lib/useJobPoll';
import { useResultEditor } from '@/lib/useResultEditor';

// One static page serves every job (static export has no dynamic route): the id is read from ?id= on the client.
export default function JobPage() {
  return (
    <Suspense fallback={<p className="muted" aria-busy="true">Loading the job</p>}>
      <JobFromUrl />
    </Suspense>
  );
}

const UploadLink = ({ children = 'Upload' }: { children?: string }) => <Link className="link" href="/workspace/">{children}</Link>;

/** A short message in place of the job: no id, not found, could not load. */
function JobMessage({ title, text, alert, onRetry }: { title: string; text: string; alert?: boolean; onRetry?: () => void }) {
  return (
    <div className="card state-page state-card" role={alert ? 'alert' : undefined}>
      <div className="inner">
        <h1 className="view-title">{title}</h1>
        <p>{text}</p>
        {onRetry && <button type="button" className="btn btn-primary" onClick={onRetry}>Retry</button>}
        <Link className="btn" href="/workspace/"><Icon name="upload" />Upload</Link>
      </div>
    </div>
  );
}

function JobFromUrl() {
  const id = useSearchParams().get('id');
  if (!id) return <JobMessage title="No job selected" text="Open a job from History, or start a new one." />;
  return <JobView key={id} id={id} />;
}

function JobView({ id }: { id: string }) {
  const { job, error, retry } = useJobPoll(id);

  if (error && !job) {
    return error.status === 404
      ? <JobMessage alert title="This job was not found" text="It may have been deleted, or the link is wrong." />
      : <JobMessage alert title="This job could not be loaded" text={`${error.message} ${error.retryable ? 'Trying again.' : ''}`.trim()} onRetry={error.retryable ? undefined : retry} />;
  }
  if (job?.status === 'done') return <DoneJob job={job} />;

  // Checking, queued, running, or failed: the same status block as the upload page (it shows the server message when failed).
  return (
    <>
      <div className="page-head"><h1>{job?.name ?? 'Job'}</h1></div>
      <div style={{ maxWidth: 640 }}><JobStatus jobId={id} /></div>
      {job?.status === 'failed' && <p className="job-again"><UploadLink>Upload another file</UploadLink></p>}
    </>
  );
}

type Mode = 'split' | 'editor';
const MODE_KEY = 'lp-job-view';
const FORMATS = [['xlsx', 'Excel'], ['csv', 'CSV'], ['md', 'Markdown']] as const;

/** The remembered view, read after mount so the first render matches the prerendered page. */
function useViewMode() {
  const [mode, setMode] = useState<Mode>('split');
  useEffect(() => {
    try { if (localStorage.getItem(MODE_KEY) === 'editor') setMode('editor'); } catch { /* storage blocked: split view */ }
  }, []);
  return [mode, (m: Mode) => {
    setMode(m);
    try { localStorage.setItem(MODE_KEY, m); } catch { /* not remembered */ }
  }] as const;
}

function DoneJob({ job }: { job: Job }) {
  const { api } = useAuth();
  const editor = useResultEditor(job.id);
  const [mode, setMode] = useViewMode();
  const [selected, setSelected] = useState<number | null>(null);
  const [exporting, setExporting] = useState(false);
  const templatesOn = useScreen('templates');
  const orig = useRef<HTMLDivElement>(null);
  const name = job.name ?? 'original';

  const { data: parties } = useQuery({
    queryKey: ['parties'],
    queryFn: () => api.get<{ id: string; name: string }[]>('/parties'),
    enabled: !!job.party_id,
    retry: false,
  });
  const party = Array.isArray(parties) ? parties.find((p) => p.id === job.party_id)?.name : undefined;

  // Motion rule 3: the line of the original that matches the selected row fades in and scrolls to the middle.
  // Matching is by the row's longest text cell (the narration). A PDF or image cannot be searched, so nothing is highlighted there.
  const needle = selected === null ? '' : Object.values(editor.rows[selected] ?? {}).reduce<string>((best, v) => (typeof v === 'string' && v.trim().length > best.length ? v.trim() : best), '').toLowerCase();
  useEffect(() => {
    if (!needle || mode === 'editor') return;
    const line = [...(orig.current?.querySelectorAll<HTMLElement>('tr, p, li') ?? [])].find((e) => e.textContent?.toLowerCase().includes(needle));
    if (!line) return;
    line.classList.add('line-hl');
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    line.scrollIntoView?.({ behavior: reduce ? 'auto' : 'smooth', block: 'center' });
    return () => line.classList.remove('line-hl');
  }, [needle, mode]);

  /** Export always reflects the latest saved revision, so unsaved edits are saved first; if that fails nothing is exported. */
  async function exportAs(format: string) {
    setExporting(true);
    try {
      if (editor.dirty && !(await editor.save())) return;
      const blob = await api.blob(`/jobs/${encodeURIComponent(job.id)}/export?format=${format}`);
      saveBlob(blob, `${name.replace(/\.[^.]+$/, '')}.${format}`);
    } catch (e) {
      editor.notify(e instanceof ApiError ? e.message : 'The export failed. Try again.');
    } finally {
      setExporting(false);
    }
  }

  const exportRow = (
    <div className="export-row">
      <span className="muted small">{editor.dirty ? 'Export saves your edits as a new revision first' : 'Export the latest saved revision'}</span>
      {FORMATS.map(([format, label]) => (
        <button key={format} type="button" className={format === 'xlsx' ? 'btn btn-primary btn-sm' : 'btn btn-sm'} disabled={exporting || editor.busy || !editor.result} onClick={() => void exportAs(format)}>
          <Icon name="download" />
          {label}
        </button>
      ))}
    </div>
  );

  return (
    <>
      <div className="job-head">
        <div style={{ minWidth: 0 }}>
          <h1>{job.name ?? 'Job'}</h1>
          {party && <p className="muted small">Party: {party}</p>}
        </div>
        <div className="tabs-list" role="group" aria-label="View" style={{ '--n': 2, '--i': mode === 'editor' ? 1 : 0 } as CSSProperties}>
          <button type="button" aria-pressed={mode === 'split'} onClick={() => setMode('split')}>Split view</button>
          <button type="button" aria-pressed={mode === 'editor'} onClick={() => setMode('editor')}>Editor</button>
        </div>
      </div>
      <div className={`job${mode === 'editor' ? ' is-editor' : ''}`}>
        <div className="job-orig" ref={orig} hidden={mode === 'editor'}>
          <FilePreview jobId={job.id} fileName={name} />
        </div>
        <ResultEditor
          editor={editor}
          onSelectRow={setSelected}
          footer={
            <>
              {exportRow}
              {templatesOn && editor.result && (
                <SaveTemplate partyId={job.party_id} partyName={party} columns={editor.result.columns} onSaved={editor.notify} />
              )}
            </>
          }
        />
      </div>
    </>
  );
}
