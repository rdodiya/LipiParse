'use client';

import Link from 'next/link';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';
import { useJobPoll, type Job } from '@/lib/useJobPoll';

/** One plain-words line per real state. Queued is text only; only a running job gets motion. */
export const statusText = (s: Job['status']) =>
  ({ queued: 'Waiting in queue', running: 'Reading the document', done: 'Done', failed: 'Failed' })[s];

export const jobHref = (id: string) => `/workspace/job/?id=${encodeURIComponent(id)}`;

/** Live status of one job: polls until it is done or failed. */
export default function JobStatus({ jobId }: { jobId: string }) {
  const { job, error, retry, retrying } = useJobPoll(jobId);
  const name = job?.name ?? 'Your file';

  let body;
  // A request error is shown unless the job already ended (the job's own failure has its own text below), or it is a blip the polling will retry.
  if (error && job?.status !== 'done' && job?.status !== 'failed' && !(job && error.retryable)) {
    body = (
      <p>
        <Mark kind="fail" />This job could not be checked. {error.message}
        {error.retryable ? ' Trying again.' : <> <button type="button" className="btn btn-sm" disabled={retrying} onClick={retry}>Retry</button></>}
      </p>
    );
  } else if (!job) {
    body = <p className="muted">Checking the job</p>;
  } else if (job.status === 'done') {
    body = (
      <p>
        <Mark kind="ok" />Done. {name} has been read.{' '}
        <Link className="strong" href={jobHref(job.id)}>Open the result</Link>
      </p>
    );
  } else if (job.status === 'failed') {
    body = (
      <p>
        <Mark kind="fail" />
        {job.error?.message ?? 'The file could not be read.'} Check the file, then upload it again or choose another.
      </p>
    );
  } else {
    body = job.status === 'queued'
      ? <p className="muted"><Icon name="clock" className="mk" />{statusText(job.status)}</p>
      : <p>{statusText(job.status)}</p>;
  }

  return (
    <section className="card card-content job-status" aria-label="Upload status">
      <div className="file-row">
        <span className="file-ico"><Icon name="file" /></span>
        <p className="strong small" style={{ overflowWrap: 'anywhere' }}>{job?.name ?? ''}</p>
      </div>
      <div role="status">{body}</div>
      {/* Honest loop: this only exists while the job is actually running. */}
      {job?.status === 'running' && <div className="sweep" aria-hidden="true" />}
    </section>
  );
}
