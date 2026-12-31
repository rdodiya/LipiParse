import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, renderHook, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';

// The components read the API from useAuth(); give them a fake one.
const fake = vi.hoisted(() => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock('@/lib/auth', () => ({ useAuth: () => ({ api: fake.api }) }));

import Usage from '@/components/Usage';
import { usePlan } from '@/lib/usePlan';
import { useJobPoll, type Job } from '@/lib/useJobPoll';

const client = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });
const wrap = (c: QueryClient) => ({ children }: { children: ReactNode }) => <QueryClientProvider client={c}>{children}</QueryClientProvider>;
const job = (status: Job['status']): Job => ({ id: '7', status });

afterEach(() => {
  cleanup();
  fake.api.get.mockReset();
});

describe('Usage', () => {
  it('shows each field the service sent, in plain words', async () => {
    fake.api.get.mockResolvedValue({ scans_used: 8, scans_left: 2, pages_used: 40, pages_left: 1250, trial_pages_left: 6, max_pages_per_scan: 5, annual_until: '2027-03-31' });
    render(<Usage />, { wrapper: wrap(client()) });
    const group = await screen.findByRole('group', { name: 'Usage' });
    const text = (label: string) => screen.getByText(label).nextElementSibling!.textContent;
    expect(fake.api.get).toHaveBeenCalledWith('/me/plan');
    expect(group.textContent).toContain('Usage');
    expect(text('Scans used')).toBe('8');
    expect(text('Scans left')).toBe('2');
    expect(text('Pages used')).toBe('40');
    expect(text('Pages left')).toBe('1,250');
    expect(text('Trial pages left')).toBe('6');
    expect(text('Max pages per scan')).toBe('5');
    expect(text('Plan ends')).toMatch(/31 Mar 2027/);
  });

  it('shows only the fields present, and a zero is still shown', async () => {
    fake.api.get.mockResolvedValue({ pages_left: 0, scans_used: 3 });
    render(<Usage />, { wrapper: wrap(client()) });
    expect((await screen.findByText('Pages left')).nextElementSibling!.textContent).toBe('0');
    expect(screen.getByText('Scans used')).toBeTruthy();
    expect(screen.queryByText('Scans left')).toBeNull();
    expect(screen.queryByText('Plan ends')).toBeNull();
  });

  it('is hidden when there are no limits ({}), while loading, and when the request fails', async () => {
    fake.api.get.mockResolvedValue({});
    const { container, unmount } = render(<Usage />, { wrapper: wrap(client()) });
    await waitFor(() => expect(fake.api.get).toHaveBeenCalled());
    await new Promise((r) => setTimeout(r, 20));
    expect(container.innerHTML).toBe('');
    unmount();

    fake.api.get.mockRejectedValue(new Error('down'));
    const failing = render(<Usage />, { wrapper: wrap(client()) });
    await waitFor(() => expect(fake.api.get).toHaveBeenCalledTimes(2));
    await new Promise((r) => setTimeout(r, 20));
    expect(failing.container.innerHTML).toBe('');
  });
});

describe('usage refreshes', () => {
  it('asks for the plan again when a job reaches done', async () => {
    fake.api.get.mockImplementation(async (path: string) => {
      if (path === '/me/plan') return { scans_used: fake.api.get.mock.calls.filter(([p]) => p === '/me/plan').length };
      return fake.api.get.mock.calls.filter(([p]) => p === '/jobs/7').length < 2 ? job('running') : job('done');
    });
    const c = client();
    render(<Usage />, { wrapper: wrap(c) });
    expect((await screen.findByText('Scans used')).nextElementSibling!.textContent).toBe('1');
    renderHook(() => useJobPoll('7', 10), { wrapper: wrap(c) });
    await waitFor(() => expect(screen.getByText('Scans used').nextElementSibling!.textContent).toBe('2'));
  });

  it('asks again when a job fails, but not for a job that was already finished when first seen', async () => {
    const plan = () => fake.api.get.mock.calls.filter(([p]) => p === '/me/plan').length;
    fake.api.get.mockImplementation(async (path: string) => {
      if (path === '/me/plan') return { scans_used: plan() };
      return fake.api.get.mock.calls.filter(([p]) => p === '/jobs/8').length < 2 ? job('running') : { ...job('failed'), id: '8' };
    });
    const c = client();
    renderHook(() => usePlan(), { wrapper: wrap(c) });
    await waitFor(() => expect(plan()).toBe(1));
    renderHook(() => useJobPoll('8', 10), { wrapper: wrap(c) });
    await waitFor(() => expect(plan()).toBe(2));

    fake.api.get.mockImplementation(async (path: string) => (path === '/me/plan' ? { scans_used: plan() } : { ...job('done'), id: '9' }));
    const done = renderHook(() => useJobPoll('9', 10), { wrapper: wrap(c) });
    await waitFor(() => expect(done.result.current.job?.status).toBe('done'));
    await new Promise((r) => setTimeout(r, 50));
    expect(plan()).toBe(2);
  });
});
