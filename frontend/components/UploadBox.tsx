'use client';

import { useId, useState, type DragEvent } from 'react';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';
import PasswordPrompt from '@/components/PasswordPrompt';
import { PlansLink } from '@/components/RequireScreen';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { AppConfig } from '@/lib/config';
import type { Job } from '@/lib/useJobPoll';

const TYPES = ['pdf', 'jpg', 'jpeg', 'png', 'tif', 'tiff', 'docx']; // what the OCR module reads; Word is .docx only (not .doc or .docm)
const DOCX_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
export const ACCEPT = [...TYPES.map((t) => `.${t}`), DOCX_MIME].join(',');
const MB = 1024 * 1024;

export type UploadProblem = 'too_large' | 'empty' | 'unsupported_type';
type Candidate = { name: string; size: number };

/** Checked in the browser before anything is sent. Page count (maxPages) is the server's check. */
export function validateUpload(
  file: Candidate,
  limits: AppConfig['limits'],
): { ok: true } | { ok: false; reason: UploadProblem } {
  if (file.size === 0) return { ok: false, reason: 'empty' };
  if (file.size > limits.maxFileMb * MB) return { ok: false, reason: 'too_large' };
  const ext = file.name.includes('.') ? file.name.split('.').pop()!.toLowerCase() : '';
  if (!TYPES.includes(ext)) return { ok: false, reason: 'unsupported_type' };
  return { ok: true };
}

/** The problem plus the recovery, in the user's words. */
export function uploadMessage(reason: UploadProblem, file: Candidate, limits: AppConfig['limits']): string {
  switch (reason) {
    case 'too_large':
      return `${file.name} is ${(file.size / MB).toFixed(1)} MB. The limit is ${limits.maxFileMb} MB. Choose a smaller file, or split the document and upload the parts.`;
    case 'empty':
      return `${file.name} is empty. Choose a file that has pages in it.`;
    case 'unsupported_type':
      return `${file.name} is not a type LipiParse can read. Choose a PDF, JPG, PNG, TIFF or Word (.docx) file.`;
  }
}

/** Choose or drop one file, check it, send `POST /jobs`, and ask for a password when the PDF is locked. */
export default function UploadBox({
  limits,
  partyId,
  templateId,
  onStarted,
}: {
  limits: AppConfig['limits'];
  partyId?: string;
  templateId?: string;
  onStarted: (job: Job) => void;
}) {
  const { api } = useAuth();
  const [notice, setNotice] = useState<{ text: string; trial?: boolean } | null>(null);
  const [locked, setLocked] = useState<{ file: File; wrong: boolean } | null>(null); // the file waits; the password never does
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const msgId = useId();

  async function send(file: File, password?: string) {
    setBusy(true);
    setNotice(null);
    try {
      const form = new FormData();
      form.append('file', file);
      if (partyId) form.append('party_id', partyId);
      if (templateId) form.append('template_id', templateId);
      if (password) form.append('password', password); // plain request body only
      const job = await api.post<Job>('/jobs', form);
      setLocked(null);
      onStarted(job);
    } catch (e) {
      if (e instanceof ApiError && (e.code === 'password_required' || e.code === 'password_wrong')) {
        setLocked({ file, wrong: e.code === 'password_wrong' });
      } else {
        setLocked(null);
        const msg = e instanceof Error ? e.message : 'The upload failed.';
        const hint = e instanceof ApiError && e.code === 'template_party_mismatch' ? `${msg} Choose that template's party, or set Template to None.` : msg;
        setNotice({ text: e instanceof ApiError && e.retryable ? `${msg} Try again in a moment.` : hint, trial: e instanceof ApiError && e.code === 'trial_exhausted' });
      }
    } finally {
      setBusy(false);
    }
  }

  function choose(files: FileList | File[] | null | undefined) {
    if (busy) return; // the file input is disabled while busy, a drop is not
    const list = files ? Array.from(files) : [];
    if (list.length === 0) return;
    if (list.length > 1) return setNotice({ text: 'Upload one file at a time. Choose the file you want to read first.' });
    const file = list[0];
    const check = validateUpload(file, limits);
    if (!check.ok) return setNotice({ text: uploadMessage(check.reason, file, limits) });
    setLocked(null);
    void send(file);
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    choose(e.dataTransfer.files);
  };

  return (
    <section className="card card-content" aria-label="Choose a file">
      <label
        className="drop"
        data-over={over || undefined}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
      >
        <span className="drop-icon"><Icon name="upload" className="i-lg" /></span>
        <span className="drop-title">Drop a PDF, image or Word file here</span>
        <span className="muted">or <span className="link">choose a file</span>. Up to {limits.maxFileMb} MB and {limits.maxPages} pages.</span>
        <span className="types-row" aria-hidden="true">
          {['PDF', 'JPG', 'PNG', 'TIFF', 'DOCX'].map((t) => <span key={t} className="badge badge-outline">{t}</span>)}
        </span>
        <input
          type="file"
          accept={ACCEPT}
          aria-describedby={msgId}
          disabled={busy}
          onChange={(e) => {
            choose(e.target.files);
            e.target.value = ''; // the same file can be chosen again after a fix
          }}
        />
      </label>
      <div id={msgId} className="drop-msg">
        {busy && <p className="muted small" role="status">Uploading</p>}
        {notice && <p className="msg-fail" role="alert"><Mark kind="fail" />{notice.text}{notice.trial && <PlansLink />}</p>}
      </div>
      {locked && (
        <PasswordPrompt
          fileName={locked.file.name}
          wrong={locked.wrong}
          busy={busy}
          onSubmit={(pw) => void send(locked.file, pw)}
          onCancel={() => setLocked(null)}
        />
      )}
    </section>
  );
}
