'use client';

import { useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { useAuth } from '@/lib/auth';
import { ApiError } from '@/lib/api';

export interface Job {
  id: string;
  status: 'queued' | 'running' | 'done' | 'failed';
  error?: { code: string; message: string };
  party_id?: string;
  name?: string;
  created_at?: string;
  /** True once the user has saved a revision of their own. */
  edited_by_user?: boolean;
  /** Google Drive save: only present when the user has Drive connected. */
  drive_status?: 'pending' | 'done' | 'failed';
}

export const isActive = (j: Pick<Job, 'status'> | undefined) => j?.status === 'queued' || j?.status === 'running';

/**
 * Polls GET /jobs/{id} until the job is done or failed (then it stops: nothing polls for a finished job).
 * `error` is the request error, or the job's own error once it has failed.
 * A request error that is not retryable stops the polling; `retry` asks again (and polling resumes if it works).
 */
export function useJobPoll(jobId: string | null, intervalMs = 1500): { job: Job | undefined; error: ApiError | null; retry: () => void; retrying: boolean } {
  const { api } = useAuth();
  const { data: job, error, refetch, isFetching } = useQuery<Job, ApiError>({
    queryKey: ['job', jobId],
    queryFn: () => api.get<Job>(`/jobs/${jobId}`),
    enabled: jobId !== null,
    retry: false, // a failed poll is retried by the next interval tick
    refetchInterval: (q) => {
      if (q.state.error && !q.state.error.retryable) return false; // e.g. 404: polling again cannot help
      const status = q.state.data?.status;
      return status === 'done' || status === 'failed' ? false : intervalMs;
    },
  });
  const failed = useMemo(
    () => (job?.status === 'failed' && job.error ? new ApiError(job.error.code, job.error.message, false, 200) : null),
    [job?.status, job?.error],
  );
  return { job, error: error ?? failed, retry: () => void refetch(), retrying: isFetching };
}
