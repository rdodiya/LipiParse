import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';

const fake = vi.hoisted(() => ({ api: { get: vi.fn(), patch: vi.fn() }, subject: 'u1' }));
vi.mock('@/lib/auth', () => ({ useAuth: () => ({ api: fake.api, subject: fake.subject }) }));

import ResultEditor from '@/components/ResultEditor';
import { clearDrafts, getDraft } from '@/lib/drafts';
import type { Detail, JobResult } from '@/lib/results';
import { useResultEditor } from '@/lib/useResultEditor';

const COLUMNS = [{ field: 'narration', header: 'Narration' }];
const DETAILS: Detail[] = [
  { label: 'Account Name', value: 'Mr. A B Example', place: 'before' },
  { label: 'IFSC', value: 'ABCD0000000', place: 'before' },
  { label: 'Computer generated statement.', value: '', place: 'after' },
];
const result = (revision: number, details: Detail[] | undefined = DETAILS, text = 'Rent'): JobResult =>
  ({ revision, edited_by_user: revision > 1, columns: COLUMNS, rows: [{ narration: text }], checks: [], details });
const Page = ({ readOnly }: { readOnly?: boolean }) => <ResultEditor editor={useResultEditor('7')} readOnly={readOnly} />;
const box = (name: string) => screen.getByRole('textbox', { name }) as HTMLInputElement;
const type = (name: string, text: string, key = 'Enter') => {
  const input = box(name);
  fireEvent.focus(input);
  fireEvent.change(input, { target: { value: text } });
  fireEvent.keyDown(input, { key });
};
const save = () => fireEvent.click(screen.getByRole('button', { name: 'Save revision' }));
const stale = () => new ApiError('stale_revision', 'Someone else saved a newer revision.', false, 409);

afterEach(() => {
  cleanup();
  clearDrafts();
  fake.subject = 'u1';
  fake.api.get.mockReset();
  fake.api.patch.mockReset();
  vi.restoreAllMocks();
});

describe('editing the document details', () => {
  it('shows each label and value as an input and an edit is an unsaved change', async () => {
    fake.api.get.mockResolvedValue(result(1));
    render(<Page />);
    expect((await screen.findByRole('textbox', { name: 'Document details label 1' }) as HTMLInputElement).value).toBe('Account Name');
    expect(box('Document details value 2').value).toBe('ABCD0000000');
    expect(box('Text after the table label 1').value).toBe('Computer generated statement.');
    expect(screen.queryByText('Unsaved changes')).toBeNull();
    type('Document details value 1', 'Mrs. C D Sample');
    expect(box('Document details value 1').value).toBe('Mrs. C D Sample');
    expect(screen.getByText('Unsaved changes')).toBeTruthy();
  });

  it('Escape abandons the typing and Enter or leaving the input commits it', async () => {
    fake.api.get.mockResolvedValue(result(1));
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Document details label 1' });
    type('Document details label 1', 'Holder', 'Escape');
    expect(box('Document details label 1').value).toBe('Account Name');
    expect(screen.queryByText('Unsaved changes')).toBeNull();
    fireEvent.change(box('Document details label 1'), { target: { value: 'Holder' } });
    fireEvent.blur(box('Document details label 1'));
    expect(box('Document details label 1').value).toBe('Holder');
    expect(screen.getByText('Unsaved changes')).toBeTruthy();
  });

  it('saves the edited details with the rows as one new revision', async () => {
    fake.api.get.mockResolvedValue(result(1));
    const edited = [{ ...DETAILS[0], value: 'ભાડું ચૂકવ્યું' }, DETAILS[1], DETAILS[2]];
    fake.api.patch.mockResolvedValue(result(2, edited));
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Document details label 1' });
    type('Document details value 1', 'ભાડું ચૂકવ્યું');
    save();
    await screen.findByText(/revision 2, edited by you/i);
    expect(fake.api.patch).toHaveBeenCalledWith('/jobs/7/result', { base_revision: 1, rows: [{ narration: 'Rent' }], details: edited });
    expect(screen.queryByText('Unsaved changes')).toBeNull();
    expect(box('Document details value 1').value).toBe('ભાડું ચૂકવ્યું');
  });

  it('a rows-only edit sends no details, so the stored ones are kept', async () => {
    fake.api.get.mockResolvedValue(result(1));
    fake.api.patch.mockResolvedValue(result(2, DETAILS, 'Rent, April'));
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Narration, row 1' });
    type('Narration, row 1', 'Rent, April');
    save();
    await screen.findByText(/^Revision 2/);
    expect(fake.api.patch).toHaveBeenCalledWith('/jobs/7/result', { base_revision: 1, rows: [{ narration: 'Rent, April' }] });
  });

  it('adds a detail to either group and removes one', async () => {
    fake.api.get.mockResolvedValue(result(1));
    fake.api.patch.mockResolvedValue(result(2, []));
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Document details label 1' });
    fireEvent.click(screen.getByRole('button', { name: 'Add detail to Document details' }));
    expect(box('Document details label 3').value).toBe('');
    await waitFor(() => expect(document.activeElement).toBe(box('Document details label 3')));
    type('Document details label 3', 'PAN');
    type('Document details value 3', 'ABCDE1234F');
    fireEvent.click(screen.getByRole('button', { name: 'Add detail to Text after the table' }));
    type('Text after the table label 2', 'Page 1 of 1');
    fireEvent.click(screen.getByRole('button', { name: 'Remove Document details line 1' }));
    expect(box('Document details label 1').value).toBe('IFSC');
    expect(screen.getByText('Unsaved changes')).toBeTruthy();
    save();
    await screen.findByText(/^Revision 2/);
    expect(fake.api.patch.mock.calls[0][1].details).toEqual([
      DETAILS[1],
      DETAILS[2],
      { label: 'PAN', value: 'ABCDE1234F', place: 'before' },
      { label: 'Page 1 of 1', value: '', place: 'after' },
    ]);
  });

  it('removing the last detail of a group still saves, and the group can be refilled', async () => {
    fake.api.get.mockResolvedValue(result(1, [DETAILS[2]]));
    fake.api.patch.mockResolvedValue(result(2, []));
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Text after the table label 1' });
    fireEvent.click(screen.getByRole('button', { name: 'Remove Text after the table line 1' }));
    save();
    await screen.findByText(/^Revision 2/);
    expect(fake.api.patch).toHaveBeenCalledWith('/jobs/7/result', { base_revision: 1, rows: [{ narration: 'Rent' }], details: [] });
    expect(screen.getByRole('button', { name: 'Add detail to Document details' })).toBeTruthy();
  });

  it('a result without details can still get some', async () => {
    fake.api.get.mockResolvedValue(result(1, undefined));
    render(<Page />);
    fireEvent.click(await screen.findByRole('button', { name: 'Add detail to Document details' }));
    type('Document details label 1', 'Account Name');
    expect(screen.getByText('Unsaved changes')).toBeTruthy();
  });

  it('read only shows the details as plain text, with nothing to edit', async () => {
    fake.api.get.mockResolvedValue(result(1));
    render(<Page readOnly />);
    await screen.findByText('Mr. A B Example');
    expect(screen.queryByRole('textbox', { name: /Document details/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /Add detail/ })).toBeNull();
  });
});

describe('unsaved detail edits', () => {
  it('survive an expired sign-in and come back for the same user', async () => {
    fake.api.get.mockResolvedValue(result(1));
    fake.api.patch.mockRejectedValue(new ApiError('unauthorized', 'Sign in', false, 401));
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Document details label 1' });
    type('Document details value 1', 'Mrs. C D Sample');
    save();
    expect(await screen.findByText(/sign-in expired/i)).toBeTruthy();
    expect(getDraft('u1', '7')?.details?.[0].value).toBe('Mrs. C D Sample');

    cleanup(); // the page unmounts, the user signs in again, the job page opens afresh
    render(<Page />);
    await waitFor(() => expect(box('Document details value 1').value).toBe('Mrs. C D Sample'));
    expect(screen.getByText('Unsaved changes')).toBeTruthy();
  });

  it('are kept on a stale revision, and Save mine sends them on top of the newest one', async () => {
    fake.api.get.mockResolvedValueOnce(result(1));
    fake.api.patch.mockRejectedValueOnce(stale());
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Document details label 1' });
    type('Document details value 1', 'Mine');
    save();
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toMatch(/newer revision/);
    expect(box('Document details value 1').value).toBe('Mine');
    expect(screen.getByText('Unsaved changes')).toBeTruthy();

    fake.api.get.mockResolvedValueOnce(result(2, DETAILS, 'Theirs'));
    const mine = [{ ...DETAILS[0], value: 'Mine' }, DETAILS[1], DETAILS[2]];
    fake.api.patch.mockResolvedValueOnce(result(3, mine, 'Theirs'));
    fireEvent.click(within(alert).getByRole('button', { name: 'Save mine as a new revision' }));
    await screen.findByText(/^Revision 3/);
    expect(fake.api.patch).toHaveBeenLastCalledWith('/jobs/7/result', { base_revision: 2, rows: [{ narration: 'Rent' }], details: mine });
  });

  it('Reload drops them for the newer revision', async () => {
    fake.api.get.mockResolvedValueOnce(result(1));
    fake.api.patch.mockRejectedValueOnce(stale());
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Document details label 1' });
    type('Document details value 1', 'Mine');
    save();
    const reload = await screen.findByRole('button', { name: /reload newer/i });
    fake.api.get.mockResolvedValue(result(2, [{ ...DETAILS[0], value: 'Theirs' }]));
    fireEvent.click(reload);
    await waitFor(() => expect(box('Document details value 1').value).toBe('Theirs'));
    expect(screen.queryByText('Unsaved changes')).toBeNull();
  });

  it('Revert to original restores the original details with the rows', async () => {
    const edited = [{ ...DETAILS[0], value: 'Edited' }];
    fake.api.get.mockResolvedValueOnce(result(2, edited)).mockResolvedValueOnce(result(1));
    fake.api.patch.mockResolvedValue(result(3));
    render(<Page />);
    await screen.findByRole('textbox', { name: 'Document details label 1' });
    fireEvent.click(screen.getByRole('button', { name: 'Revert to original' }));
    await screen.findByText(/Revision 3/);
    expect(fake.api.patch).toHaveBeenCalledWith('/jobs/7/result', { base_revision: 2, rows: [{ narration: 'Rent' }], details: DETAILS });
  });
});
