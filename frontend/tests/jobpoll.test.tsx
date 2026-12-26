import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';

// The hooks and components read the API from useAuth(); give them a fake one.
const fake = vi.hoisted(() => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock('@/lib/auth', () => ({ useAuth: () => ({ api: fake.api }) }));

import JobStatus from '@/components/JobStatus';
import PasswordPrompt from '@/components/PasswordPrompt';
import UploadBox from '@/components/UploadBox';
import { useJobPoll, type Job } from '@/lib/useJobPoll';

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{children}</QueryClientProvider>
);
const job = (status: Job['status'], extra: Partial<Job> = {}): Job => ({ id: '101', status, ...extra });
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

afterEach(() => {
  cleanup();
  fake.api.get.mockReset();
  fake.api.post.mockReset();
});

describe('useJobPoll', () => {
  it('useJobPoll stops after done', async () => {
    fake.api.get.mockResolvedValueOnce(job('queued')).mockResolvedValueOnce(job('running')).mockResolvedValue(job('done'));
    const { result } = renderHook(() => useJobPoll('101', 10), { wrapper });
    await waitFor(() => expect(result.current.job?.status).toBe('done'));
    const calls = fake.api.get.mock.calls.length;
    await sleep(80);
    expect(fake.api.get.mock.calls.length).toBe(calls);
    expect(fake.api.get).toHaveBeenCalledWith('/jobs/101');
  });

  it('useJobPoll stops after failed and exposes the error', async () => {
    const error = { code: 'ocr_failed', message: 'The text could not be read from this file.' };
    fake.api.get.mockResolvedValueOnce(job('running')).mockResolvedValue(job('failed', { error }));
    const { result } = renderHook(() => useJobPoll('101', 10), { wrapper });
    await waitFor(() => expect(result.current.job?.status).toBe('failed'));
    expect(result.current.job?.error).toEqual(error);
    expect(result.current.error?.code).toBe('ocr_failed');
    const calls = fake.api.get.mock.calls.length;
    await sleep(80);
    expect(fake.api.get.mock.calls.length).toBe(calls);
  });

  it('does nothing without a job id, and stops on a request error that retrying cannot fix', async () => {
    const idle = renderHook(() => useJobPoll(null, 10), { wrapper });
    await sleep(30);
    expect(fake.api.get).not.toHaveBeenCalled();
    expect(idle.result.current.job).toBeUndefined();

    fake.api.get.mockRejectedValue(new ApiError('not_found', 'No such job.', false, 404));
    const { result } = renderHook(() => useJobPoll('999', 10), { wrapper });
    await waitFor(() => expect(result.current.error?.code).toBe('not_found'));
    const calls = fake.api.get.mock.calls.length;
    await sleep(80);
    expect(fake.api.get.mock.calls.length).toBe(calls);
  });
});

describe('JobStatus', () => {
  it('a running job whose polling stops on an error shows the error and a Retry, not "Reading the document"', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(['job', '101'], job('running'));
    fake.api.get.mockRejectedValueOnce(new ApiError('forbidden', 'Not allowed.', false, 403));
    render(<QueryClientProvider client={client}><JobStatus jobId="101" /></QueryClientProvider>);
    expect(await screen.findByText(/could not be checked/)).toBeTruthy();
    expect(screen.queryByText('Reading the document')).toBeNull();

    fake.api.get.mockResolvedValue(job('running'));
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByText('Reading the document')).toBeTruthy();
  });
});

describe('one upload at a time', () => {
  const limits = { maxPages: 3, maxFileMb: 10 };
  const file = (name: string) => new File(['%PDF-1.4 x'], name, { type: 'application/pdf' });

  it('a second drop while an upload is out starts nothing', async () => {
    let finish: (j: Job) => void = () => {};
    fake.api.post.mockReturnValue(new Promise<Job>((r) => (finish = r)));
    render(<UploadBox limits={limits} onStarted={vi.fn()} />, { wrapper });
    const zone = document.querySelector('label.drop')!;
    fireEvent.drop(zone, { dataTransfer: { files: [file('a.pdf')] } });
    await screen.findByText('Uploading');
    fireEvent.drop(zone, { dataTransfer: { files: [file('b.pdf')] } });
    expect(fake.api.post).toHaveBeenCalledTimes(1);
    await act(async () => finish(job('queued')));
  });

  it('Cancel cannot be pressed while the password is being checked', async () => {
    fake.api.post.mockRejectedValueOnce(new ApiError('password_required', 'locked', false, 422));
    render(<UploadBox limits={limits} onStarted={vi.fn()} />, { wrapper });
    fireEvent.change(document.querySelector('input[type=file]')!, { target: { files: [file('locked.pdf')] } });
    fireEvent.change(await screen.findByLabelText('PDF password'), { target: { value: 'pw' } });
    fake.api.post.mockReturnValue(new Promise(() => {}));
    fireEvent.click(screen.getByRole('button', { name: 'Unlock and upload' }));
    await waitFor(() => expect((screen.getByRole('button', { name: 'Cancel' }) as HTMLButtonElement).disabled).toBe(true));
  });
});

describe('upload with a locked PDF', () => {
  const limits = { maxPages: 3, maxFileMb: 10 };
  const pick = (name: string) => {
    const input = document.querySelector('input[type=file]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(['%PDF-1.4 x'], name, { type: 'application/pdf' })] } });
  };

  it('a password_required error opens PasswordPrompt and the retry sends the password', async () => {
    const onStarted = vi.fn();
    fake.api.post
      .mockRejectedValueOnce(new ApiError('password_required', 'This PDF is locked. Enter its password.', false, 422))
      .mockResolvedValueOnce(job('queued'));
    render(<UploadBox limits={limits} onStarted={onStarted} />, { wrapper });

    pick('locked.pdf');
    const field = await screen.findByLabelText('PDF password');
    expect(screen.getByText('This PDF is locked. Enter its password.')).toBeTruthy();
    expect((fake.api.post.mock.calls[0][1] as FormData).get('password')).toBeNull();

    fireEvent.change(field, { target: { value: 'secret' } });
    fireEvent.click(screen.getByRole('button', { name: 'Unlock and upload' }));

    await waitFor(() => expect(onStarted).toHaveBeenCalledWith(job('queued')));
    const form = fake.api.post.mock.calls[1][1] as FormData;
    expect(fake.api.post.mock.calls[1][0]).toBe('/jobs');
    expect(form.get('password')).toBe('secret');
    expect((form.get('file') as File).name).toBe('locked.pdf');
    expect(screen.queryByLabelText('PDF password')).toBeNull(); // prompt closed, password gone
  });

  it('a wrong password asks again with a message that says what to do', async () => {
    fake.api.post
      .mockRejectedValueOnce(new ApiError('password_required', 'locked', false, 422))
      .mockRejectedValueOnce(new ApiError('password_wrong', 'wrong', false, 422));
    render(<UploadBox limits={limits} onStarted={vi.fn()} />, { wrapper });
    pick('locked.pdf');
    fireEvent.change(await screen.findByLabelText('PDF password'), { target: { value: 'nope' } });
    fireEvent.click(screen.getByRole('button', { name: 'Unlock and upload' }));
    expect(await screen.findByText(/did not open the PDF/)).toBeTruthy();
    expect((screen.getByLabelText('PDF password') as HTMLInputElement).value).toBe(''); // cleared, not kept
  });

  it('refuses an oversize file before any request is made', () => {
    render(<UploadBox limits={limits} onStarted={vi.fn()} />, { wrapper });
    const input = document.querySelector('input[type=file]') as HTMLInputElement;
    const big = new File(['x'], 'huge.pdf', { type: 'application/pdf' });
    Object.defineProperty(big, 'size', { value: 11 * 1024 * 1024 });
    fireEvent.change(input, { target: { files: [big] } });
    expect(screen.getByRole('alert').textContent).toMatch(/huge\.pdf.*10 MB/);
    expect(fake.api.post).not.toHaveBeenCalled();
  });

  it('PasswordPrompt hands the password over once and clears it', () => {
    const onSubmit = vi.fn();
    render(<PasswordPrompt fileName="a.pdf" onSubmit={onSubmit} onCancel={vi.fn()} />);
    const field = screen.getByLabelText('PDF password') as HTMLInputElement;
    fireEvent.change(field, { target: { value: 'secret' } });
    fireEvent.submit(field.form!);
    expect(onSubmit).toHaveBeenCalledWith('secret');
    expect(field.value).toBe('');
  });
});
