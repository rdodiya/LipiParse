import { describe, expect, it } from 'vitest';
import { uploadMessage, validateUpload } from '@/components/UploadBox';

const limits = { maxPages: 3, maxFileMb: 10 };
const MB = 1024 * 1024;

describe('validateUpload', () => {
  it('validateUpload rejects a file over maxFileMb', () => {
    expect(validateUpload({ name: 'big.pdf', size: 10 * MB + 1 }, limits)).toEqual({ ok: false, reason: 'too_large' });
    expect(validateUpload({ name: 'edge.pdf', size: 10 * MB }, limits)).toEqual({ ok: true });
  });

  it('validateUpload rejects an empty file', () => {
    expect(validateUpload({ name: 'none.pdf', size: 0 }, limits)).toEqual({ ok: false, reason: 'empty' });
  });

  it('refuses a type LipiParse cannot read, whatever the case of the extension', () => {
    expect(validateUpload({ name: 'notes.txt', size: 5 }, limits)).toEqual({ ok: false, reason: 'unsupported_type' });
    expect(validateUpload({ name: 'noextension', size: 5 }, limits)).toEqual({ ok: false, reason: 'unsupported_type' });
    for (const name of ['a.PDF', 'b.jpg', 'c.JPEG', 'd.png', 'e.tif', 'f.TIFF']) {
      expect(validateUpload({ name, size: 5 }, limits)).toEqual({ ok: true });
    }
  });

  it('refuses Word files: the service cannot read them yet', () => {
    for (const name of ['letter.docx', 'old.doc']) {
      expect(validateUpload({ name, size: 5 }, limits)).toEqual({ ok: false, reason: 'unsupported_type' });
    }
  });

  it('messages state the problem and the recovery', () => {
    const big = uploadMessage('too_large', { name: 'big.pdf', size: 14.2 * MB }, limits);
    expect(big).toContain('big.pdf');
    expect(big).toContain('14.2 MB');
    expect(big).toContain('10 MB');
    expect(uploadMessage('empty', { name: 'none.pdf', size: 0 }, limits)).toMatch(/empty/);
    const type = uploadMessage('unsupported_type', { name: 'notes.txt', size: 5 }, limits);
    expect(type).toMatch(/PDF, JPG, PNG or TIFF/);
    expect(type).not.toMatch(/Word|docx/);
  });
});
