'use client';

import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';
import { jobHref, statusText } from '@/components/JobStatus';
import type { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { isActive, type Job } from '@/lib/useJobPoll';

export const date = (iso?: string) =>
  iso ? new Date(iso).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) : '';

/** A job's state in words, with a tick or ringed cross when it has finished (a clock while it waits). */
export function StatusCell({ status }: { status: Job['status'] }) {
  return (
    <span className="status-cell">
      {status === 'done' && <Mark kind="ok" />}
      {status === 'failed' && <Mark kind="fail" />}
      {status === 'queued' && <Icon name="clock" className="mk muted" />}
      {statusText(status)}
    </span>
  );
}

/** The latest jobs. Re-checks every 3 s only while one of them is still waiting or running. */
export default function RecentJobs({ limit = 5 }: { limit?: number }) {
  const { api } = useAuth();
  const { data, error, refetch } = useQuery<Job[], ApiError>({
    queryKey: ['jobs'],
    queryFn: () => api.get<Job[]>('/jobs'),
    retry: false,
    refetchInterval: (q) => (q.state.data?.some(isActive) ? 3000 : false),
  });

  if (error) {
    return (
      <div className="card empty" role="alert">
        <span className="empty-icon"><Mark kind="fail" /></span>
        <p>Recent jobs could not be loaded. {error.message}</p>
        <button type="button" className="btn" onClick={() => void refetch()}>Try again</button>
      </div>
    );
  }
  if (!data) return <p className="loading">Loading</p>;
  if (data.length === 0) {
    return (
      <div className="card empty">
        <span className="empty-icon"><Icon name="history" /></span>
        <p className="strong">No jobs yet</p>
        <p>Upload a file above and it will appear here.</p>
      </div>
    );
  }

  return (
    <div className="card table-wrap">
      <table className="table hover jobs stack">
        <thead>
          <tr><th>File</th><th>Date</th><th>Status</th></tr>
        </thead>
        <tbody>
          {data.slice(0, limit).map((j) => (
            <tr key={j.id}>
              <td><Link href={jobHref(j.id)} lang={/[઀-૿]/.test(j.name ?? '') ? 'gu' : undefined}>{j.name ?? `Job ${j.id}`}</Link></td>
              <td className="tnum">{date(j.created_at)}</td>
              <td><StatusCell status={j.status} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
