import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';

const fake = vi.hoisted(() => ({ api: { get: vi.fn(), patch: vi.fn() }, subject: 'u1' }));
vi.mock('@/lib/auth', () => ({ useAuth: () => ({ api: fake.api, subject: fake.subject }) }));

import ResultEditor from '@/components/ResultEditor';
import { clearDrafts, getDraft, hasDrafts } from '@/lib/drafts';
import type { JobResult } from '@/lib/results';
import { useResultEditor } from '@/lib/useResultEditor';

const COLUMNS = [{ field: 'narration', header: 'Narration' }];
const result = (revision: number, text = 'Rent'): JobResult => ({ revision, edited_by_user: revision > 1, columns: COLUMNS, rows: [{ narration: text }], checks: [] });
const Page = () => <ResultEditor editor={useResultEditor('7')} />;
const cell = () => screen.getByRole('textbox', { name: 'Narration, row 1' }) as HTMLInputElement;
const typeIn = (text: string) => {
  fireEvent.focus(cell());
  fireEvent.change(cell(), { target: { value: text } });
  fireEvent.keyDown(cell(), { key: 'Enter' });
};
const stale = () => new ApiError('stale_revision', 'Someone else saved a newer revision.', false, 409);
const later = <T,>() => {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
};

afterEach(() => {
  cleanup();
  clearDrafts();
  fake.subject = 'u1';
  fake.api.get.mockReset();
  fake.api.patch.mockReset();
  vi.restoreAllMocks();
});

describe('unsaved edits and a sign-in that expires', () => {
  it('a 401 while saving says nothing false, and the edits are there after the same user signs in again', async () => {
    fake.api.get.mockResolvedValue(result(1));
    fake.api.patch.mockRejectedValue(new ApiError('unauthorized', 'Sign in', false, 401));
    render(<Page />);
    await screen.findByText('Revision 1');
    typeIn('Rent, April');
    fireEvent.click(screen.getByRole('button', { name: 'Save revision' }));
    expect(await screen.findByText(/sign-in expired/i)).toBeTruthy();
    expect(screen.queryByText(/kept here/)).toBeNull();
    expect(getDraft('u1', '7')?.rows).toEqual([{ narration: 'Rent, April' }]);

    cleanup(); // the workspace unmounts, the user signs in again and the job page opens afresh
    render(<Page />);
    await waitFor(() => expect(cell().value).toBe('Rent, April'));
    expect(screen.getByText('Unsaved changes')).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('never shows them to another user', async () => {
    fake.api.get.mockResolvedValue(result(1));
    render(<Page />);
    await screen.findByText('Revision 1');
    typeIn('Private');
    cleanup();

    fake.subject = 'u2';
    render(<Page />);
    await screen.findByText('Revision 1');
    expect(cell().value).toBe('Rent');
    expect(screen.queryByText('Unsaved changes')).toBeNull();
  });

  it('puts them back on a newer revision with the conflict choice, not as a silent overwrite', async () => {
    fake.api.get.mockResolvedValueOnce(result(1));
    render(<Page />);
    await screen.findByText('Revision 1');
    typeIn('Mine');
    cleanup();

    fake.api.get.mockResolvedValueOnce(result(2, 'Theirs'));
    render(<Page />);
    await waitFor(() => expect(cell().value).toBe('Mine'));
    expect(screen.getByRole('alert').textContent).toMatch(/newer revision/i);
    expect(screen.getByRole('button', { name: 'Save revision' }).hasAttribute('disabled')).toBe(true);
  });

  it('forgets them once saved, and when reloaded on purpose', async () => {
    fake.api.get.mockResolvedValue(result(1));
    fake.api.patch.mockResolvedValue(result(2, 'Mine'));
    render(<Page />);
    await screen.findByText('Revision 1');
    typeIn('Mine');
    expect(hasDrafts()).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Save revision' }));
    await screen.findByText(/Revision 2/);
    expect(hasDrafts()).toBe(false);

    typeIn('Again');
    expect(hasDrafts()).toBe(true);
    fake.api.patch.mockRejectedValue(stale());
    fireEvent.click(screen.getByRole('button', { name: 'Save revision' }));
    fireEvent.click(await screen.findByRole('button', { name: /reload newer/i }));
    await waitFor(() => expect(hasDrafts()).toBe(false));
  });
});

describe('one action at a time in the editor', () => {
  it('Save mine as a new revision twice in a row saves once and shows no false conflict', async () => {
    fake.api.get.mockResolvedValueOnce(result(1));
    fake.api.patch.mockRejectedValueOnce(stale());
    render(<Page />);
    await screen.findByText('Revision 1');
    typeIn('Mine');
    fireEvent.click(screen.getByRole('button', { name: 'Save revision' }));
    const mine = await screen.findByRole('button', { name: 'Save mine as a new revision' });

    const latest = later<JobResult>();
    fake.api.get.mockReturnValueOnce(latest.promise);
    fake.api.patch.mockResolvedValueOnce(result(3, 'Mine'));
    fireEvent.click(mine);
    fireEvent.click(mine);
    await act(async () => latest.resolve(result(2, 'Theirs')));
    await screen.findByText(/Revision 3/);
    expect(fake.api.get).toHaveBeenCalledTimes(2);
    expect(fake.api.patch).toHaveBeenCalledTimes(2); // the first Save and one Save mine
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('Reload and Revert wait while a save is out, so the draft is not mixed up', async () => {
    fake.api.get.mockResolvedValueOnce(result(1));
    fake.api.patch.mockRejectedValueOnce(stale());
    render(<Page />);
    await screen.findByText('Revision 1');
    typeIn('Mine');
    fireEvent.click(screen.getByRole('button', { name: 'Save revision' }));
    const mine = await screen.findByRole('button', { name: 'Save mine as a new revision' });

    const saving = later<JobResult>();
    fake.api.get.mockResolvedValueOnce(result(2, 'Theirs'));
    fake.api.patch.mockReturnValueOnce(saving.promise);
    fireEvent.click(mine);
    await waitFor(() => expect(screen.getByRole('button', { name: /reload newer/i }).hasAttribute('disabled')).toBe(true));
    expect(screen.getByRole('button', { name: 'Revert to original' }).hasAttribute('disabled')).toBe(true);
    await act(async () => saving.resolve(result(3, 'Mine')));
    await screen.findByText(/Revision 3/);
    expect(cell().value).toBe('Mine');
  });

  it('a second Revert while the first one loads does nothing', async () => {
    fake.api.get.mockResolvedValueOnce(result(2, 'Edited'));
    render(<Page />);
    await screen.findByText(/Revision 2/);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    const original = later<JobResult>();
    fake.api.get.mockReturnValueOnce(original.promise);
    fake.api.patch.mockResolvedValue(result(3));
    const revert = screen.getByRole('button', { name: 'Revert to original' });
    fireEvent.click(revert);
    fireEvent.click(revert);
    await act(async () => original.resolve(result(1)));
    await screen.findByText(/Revision 3/);
    expect(fake.api.patch).toHaveBeenCalledTimes(1);
    expect(fake.api.get).toHaveBeenCalledTimes(2);
  });
});
