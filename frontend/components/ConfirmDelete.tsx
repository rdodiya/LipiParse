'use client';

import { useEffect, useId, useRef, useState } from 'react';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';

/**
 * "Delete {name}? This cannot be undone." as a modal. Mount it while asking, unmount it to close.
 * `onConfirm` resolves when done (the caller unmounts on success; on failure it passes `error`).
 */
export default function ConfirmDelete({ name, error, onConfirm, onCancel }: {
  name: string;
  error?: string | null;
  onConfirm: () => Promise<void>;
  onCancel: () => void;
}) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    dialog.current?.showModal();
    cancel.current?.focus(); // the safe choice, not the destructive one
    return () => {
      // Back to the button that opened it; if the row is gone (deleted), to the page heading.
      if (opener?.isConnected) return opener.focus();
      const h1 = document.querySelector('h1');
      h1?.setAttribute('tabindex', '-1');
      h1?.focus();
    };
  }, []);

  async function confirm() {
    setBusy(true);
    try {
      await onConfirm();
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      className="confirm"
      aria-labelledby={`${id}-t`}
      aria-describedby={`${id}-d`}
      onCancel={(e) => { e.preventDefault(); if (!busy) onCancel(); }} // Escape
    >
      <h2 id={`${id}-t`}>Delete {name}?</h2>
      <p id={`${id}-d`}>This cannot be undone.</p>
      {error && <p className="msg-fail" role="alert"><Mark kind="fail" />{error}</p>}
      <div className="confirm-acts">
        <button type="button" className="btn btn-ghost" ref={cancel} disabled={busy} onClick={onCancel}>Cancel</button>
        <button type="button" className="btn btn-destructive" disabled={busy} onClick={() => void confirm()}><Icon name="trash" />Delete</button>
      </div>
    </dialog>
  );
}
