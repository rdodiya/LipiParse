'use client';

import { useQuery } from '@tanstack/react-query';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';

/** GET /me/plan. Every field is optional; `{}` means no limits. */
export interface Plan {
  trial_pages_left?: number;
  pages_left?: number;
  annual_until?: string;
  scans_used?: number;
  scans_left?: number;
  pages_used?: number;
  max_pages_per_scan?: number;
}

/** One key for every reader of the plan, so a job finishing or an upload refreshes them all (see useJobPoll). */
export const PLAN_KEY = ['plan'] as const;

/** The signed-in user's plan and usage. It is refetched on window focus (the query default) and whenever PLAN_KEY is invalidated. */
export function usePlan() {
  const { api } = useAuth();
  return useQuery<Plan, ApiError>({ queryKey: PLAN_KEY, queryFn: () => api.get<Plan>('/me/plan'), retry: false });
}
