'use client';

import { useQueryClient } from '@tanstack/react-query';
import { useId, useState, type FormEvent } from 'react';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';

/** "Save as template" on a finished job: sends `{name, party_id, mapping}` (column field -> header). The service applies it to the party's next file. */
export default function SaveTemplate({
  partyId,
  partyName,
  columns,
  onSaved,
}: {
  partyId?: string;
  partyName?: string;
  columns: { field: string; header: string }[];
  onSaved: (message: string) => void;
}) {
  const { api } = useAuth();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const nameId = useId();

  async function save(e: FormEvent) {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return setProblem('Name the template first, for example the bank and layout.');
    setBusy(true);
    setProblem(null);
    try {
      await api.post('/templates', { name: trimmed, party_id: partyId ?? null, mapping: Object.fromEntries(columns.map((c) => [c.field, c.header])) });
      await queryClient.invalidateQueries({ queryKey: ['templates'] });
      setOpen(false);
      setName('');
      onSaved(`Template ${trimmed} saved`);
    } catch (err) {
      setProblem(`${err instanceof ApiError ? err.message : 'The template could not be saved.'} Try again.`);
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return <div className="export-row"><button type="button" className="btn btn-sm" onClick={() => setOpen(true)}><Icon name="templates" />Save as template</button></div>;
  }
  return (
    <form className="party-new" onSubmit={(e) => void save(e)}>
      <div className="field">
        <label htmlFor={nameId}>Template name</label>
        <input id={nameId} type="text" value={name} autoFocus onChange={(e) => setName(e.target.value)} />
      </div>
      <button type="submit" className="btn btn-primary" disabled={busy}>Save template</button>
      <button type="button" className="btn btn-ghost" onClick={() => { setOpen(false); setProblem(null); }}>Cancel</button>
      <p className="muted small">It will apply to {partyName ?? 'files with no party'}.</p>
      {problem && <p className="msg-fail" role="alert"><Mark kind="fail" />{problem}</p>}
    </form>
  );
}
