'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useId, useState, type FormEvent } from 'react';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';

export interface Party { id: string; name: string }

/** The user's parties (client workspaces). Shared by the picker, the job page and the history list. */
export function useParties() {
  const { api } = useAuth();
  return useQuery<Party[], ApiError>({
    queryKey: ['parties'],
    queryFn: () => api.get<Party[]>('/parties'),
    retry: false,
  });
}

/**
 * Choose a party, or add one without leaving the page. `value` is the party id ('' for none).
 * Without `canCreate` it is a plain filter (history) and `noneLabel` names the empty choice.
 */
export default function PartyPicker({
  value,
  onChange,
  noneLabel = 'No party',
  canCreate = true,
}: {
  value: string;
  onChange: (partyId: string) => void;
  noneLabel?: string;
  canCreate?: boolean;
}) {
  const { api } = useAuth();
  const queryClient = useQueryClient();
  const { data: parties, error, refetch } = useParties();
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const selectId = useId();
  const nameId = useId();

  async function add(e: FormEvent) {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return setProblem('Type the party name first, for example the client\'s business name.');
    setBusy(true);
    setProblem(null);
    try {
      const party = await api.post<Party>('/parties', { name: trimmed });
      await queryClient.invalidateQueries({ queryKey: ['parties'] }); // the new option exists before it is selected
      onChange(party.id);
      setName('');
      setAdding(false);
    } catch (err) {
      setProblem(`${err instanceof ApiError ? err.message : 'The party could not be added.'} Try again.`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="party-picker">
      <div className="field">
        <label htmlFor={selectId}>Party</label>
        <select id={selectId} value={value} onChange={(e) => onChange(e.target.value)} disabled={!parties}>
          <option value="">{noneLabel}</option>
          {parties?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      </div>
      {error && (
        <p className="msg-fail">
          <Mark kind="fail" />Parties could not be loaded. Carry on without one, or{' '}
          <button type="button" className="link-quiet" onClick={() => void refetch()}>try again</button>.
        </p>
      )}
      {canCreate && !adding && !error && (
        <button type="button" className="btn btn-sm" style={{ justifySelf: 'start' }} onClick={() => setAdding(true)}><Icon name="plus" />New party</button>
      )}
      {canCreate && adding && (
        <form className="party-new" onSubmit={(e) => void add(e)}>
          <div className="field">
            <label htmlFor={nameId}>Party name</label>
            <input id={nameId} type="text" value={name} autoFocus onChange={(e) => setName(e.target.value)} />
          </div>
          <button type="submit" className="btn" disabled={busy}>Add party</button>
          <button type="button" className="btn btn-ghost" onClick={() => { setAdding(false); setProblem(null); }}>Cancel</button>
          {problem && <p className="msg-fail" role="alert"><Mark kind="fail" />{problem}</p>}
        </form>
      )}
    </div>
  );
}
