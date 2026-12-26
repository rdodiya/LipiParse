'use client';

import { useId, useState } from 'react';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';

/**
 * Asks for a locked PDF's password. The password lives only in this field until submit: it is handed to
 * `onSubmit` once and the field is cleared straight away. It is never stored in state elsewhere, a cache or storage.
 */
export default function PasswordPrompt({
  fileName,
  wrong = false,
  busy = false,
  onSubmit,
  onCancel,
}: {
  fileName: string;
  wrong?: boolean;
  busy?: boolean;
  onSubmit: (password: string) => void;
  onCancel: () => void;
}) {
  const [password, setPassword] = useState('');
  const id = useId();
  return (
    <form
      className="password-prompt"
      aria-labelledby={`${id}-t`}
      onSubmit={(e) => {
        e.preventDefault();
        if (!password || busy) return;
        const p = password;
        setPassword('');
        onSubmit(p);
      }}
    >
      <div className="file-row">
        <span className="file-ico"><Icon name="lock" /></span>
        <div>
          <p id={`${id}-t`} className="strong small" style={{ overflowWrap: 'anywhere' }}>{fileName}</p>
          <p role={wrong ? 'alert' : 'status'} className={wrong ? 'msg-fail' : 'small muted'}>
            {wrong && <Mark kind="fail" />}
            {wrong ? 'That password did not open the PDF. Check it and try again.' : 'This PDF is locked. Enter its password.'}
          </p>
        </div>
      </div>
      <div className="field">
        <label htmlFor={`${id}-p`}>PDF password</label>
        <input id={`${id}-p`} type="password" autoComplete="off" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
      </div>
      <p className="muted small">It is used once to open this file and is never saved.</p>
      <div className="row">
        <button type="submit" className="btn btn-primary" disabled={!password || busy}><Icon name="lock" />Unlock and upload</button>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}
