'use client';

import Link from 'next/link';
import Mark from '@/components/Mark';
import { useJobPoll, type Job } from '@/lib/useJobPoll';

/** One plain-words line per real state. Queued is text only; only a running job gets motion. */
export const statusText = (s: Job['status']) =>
  ({ queued: 'Waiting in queue', running: 'Reading the document', done: 'Done', failed: 'Failed' })[s];

export const jobHref = (id: string) => `/workspace/job/?id=${encodeURIComponent(id)}`;

/** Live status of one job: polls until it is done or failed. */
export default function JobStatus({ jobId }: { jobId: string }) {
  const { job, error } = useJobPoll(jobId);
  const name = job?.name ?? 'Your file';

  let body;
  if (!job) {
    body = error ? (
      <p><Mark kind="fail" />This job could not be checked. {error.message}{error.retryable ? ' Trying again.' : ''}</p>
    ) : (
      <p className="muted">Checking the job</p>
    );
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
    body = <p className={job.status === 'queued' ? 'muted' : undefined}>{statusText(job.status)}</p>;
  }

  return (
    <section className="pane job-status" aria-label="Upload status">
      <p className="strong small">{job?.name ?? ''}</p>
      <div role="status">{body}</div>
      {/* Honest loop: this only exists while the job is actually running. */}
      {job?.status === 'running' && <div className="sweep" aria-hidden="true" />}
    </section>
  );
}
