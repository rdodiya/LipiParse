import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';

const fake = vi.hoisted(() => ({ api: { blob: vi.fn() } }));
vi.mock('@/lib/auth', () => ({ useAuth: () => ({ api: fake.api }) }));

import FilePreview from '@/components/FilePreview';
import { previewKind } from '@/lib/preview';

const created: string[] = [];
const revoked: string[] = [];
beforeEach(() => {
  let n = 0;
  URL.createObjectURL = vi.fn(() => {
    const u = `blob:test/${++n}`;
    created.push(u);
    return u;
  });
  URL.revokeObjectURL = vi.fn((u: string) => void revoked.push(u));
});
afterEach(() => {
  cleanup();
  fake.api.blob.mockReset();
  created.length = 0;
  revoked.length = 0;
});

describe('previewKind', () => {
  it('previewKind maps extensions', () => {
    const k = previewKind;
    expect([k('a.pdf'), k('a.JPG'), k('a.jpeg'), k('a.png'), k('a.docx')]).toEqual(['pdf', 'image', 'image', 'image', 'docx']);
    expect([k('a.xlsx'), k('a.csv'), k('a.md'), k('a.txt')]).toEqual(['grid', 'grid', 'text', 'text']);
    expect([k('a.pages'), k('noextension'), k('trailingdot.'), k('.pdf.exe')]).toEqual(['none', 'none', 'none', 'none']);
  });
});

describe('FilePreview', () => {
  it('FilePreview shows download-only for none', async () => {
    fake.api.blob.mockResolvedValue(new Blob(['x']));
    render(<FilePreview jobId="9" fileName="a.pages" />);
    expect(screen.getByText(/no preview/i)).toBeTruthy();
    const link = document.createElement('a');
    const click = vi.spyOn(link, 'click').mockImplementation(() => {});
    const make = document.createElement.bind(document);
    vi.spyOn(document, 'createElement').mockImplementation((t: string, o?: ElementCreationOptions) => (t === 'a' ? link : make(t, o)));
    fireEvent.click(screen.getByRole('button', { name: /download/i }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    expect(fake.api.blob).toHaveBeenCalledWith('/jobs/9/file');
    expect(link.download).toBe('a.pages');
    vi.restoreAllMocks();
  });

  it('shows an image from an object URL and revokes it on unmount', async () => {
    fake.api.blob.mockResolvedValue(new Blob(['x'], { type: 'image/png' }));
    const { unmount } = render(<FilePreview jobId="9" fileName="scan.png" />);
    const img = await screen.findByRole('img', { name: /original/i });
    expect(img.getAttribute('src')).toBe(created[0]);
    unmount();
    expect(revoked).toEqual(created);
  });

  it('shows a PDF in a frame typed as application/pdf', async () => {
    fake.api.blob.mockResolvedValue(new Blob(['%PDF'], { type: 'application/octet-stream' }));
    render(<FilePreview jobId="9" fileName="a.pdf" />);
    const frame = await screen.findByTitle(/original/i);
    expect(frame.getAttribute('src')).toBe(created[0]);
    expect(fake.api.blob).toHaveBeenCalledWith('/jobs/9/file');
  });

  it('shows text content as plain text, never as HTML', async () => {
    fake.api.blob.mockResolvedValue(new Blob(['# Title <b>x</b>']));
    render(<FilePreview jobId="9" fileName="a.md" />);
    expect(await screen.findByText('# Title <b>x</b>')).toBeTruthy();
    expect(document.querySelector('.doc b')).toBeNull();
  });

  it('shows a CSV as a read-only table', async () => {
    fake.api.blob.mockResolvedValue(new Blob(['date,amount\n01/01,10\n02/01,"1,200"']));
    render(<FilePreview jobId="9" fileName="a.csv" />);
    expect(await screen.findByRole('columnheader', { name: 'amount' })).toBeTruthy();
    expect(screen.getByRole('cell', { name: '1,200' })).toBeTruthy();
  });

  it('shows the API message when the file cannot be loaded', async () => {
    fake.api.blob.mockRejectedValue(new ApiError('not_found', 'That file is gone.', false, 404));
    render(<FilePreview jobId="9" fileName="a.pdf" />);
    expect(await screen.findByText(/That file is gone\./)).toBeTruthy();
  });
});
