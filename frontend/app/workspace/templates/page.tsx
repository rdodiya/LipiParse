'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import Mark from '@/components/Mark';
import PartyPicker from '@/components/PartyPicker';
import RequireScreen from '@/components/RequireScreen';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';

interface Template {
  id: string;
  name: string;
  party_id?: string | null;
  /** Column field -> header, saved from an edited result. */
  mapping: Record<string, string>;
}

export default function TemplatesPage() {
  return (
    <RequireScreen name="templates">
      <Templates />
    </RequireScreen>
  );
}

function Templates() {
  const { api } = useAuth();
  const queryClient = useQueryClient();
  const [partyId, setPartyId] = useState(''); // '' = templates saved with no party
  const [confirming, setConfirming] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const templates = useQuery<Template[], ApiError>({
    queryKey: ['templates', partyId],
    queryFn: () => api.get<Template[]>('/templates', partyId ? { party_id: partyId } : undefined),
    retry: false,
  });
  // The service filters by party; this keeps another party's template off the screen even if one slips through.
  const list = templates.data?.filter((t) => (t.party_id ?? '') === partyId);

  async function remove(t: Template) {
    setActionError(null);
    try {
      await api.del(`/templates/${encodeURIComponent(t.id)}`);
      setConfirming(null);
      await queryClient.invalidateQueries({ queryKey: ['templates'] });
    } catch (e) {
      setActionError(`${t.name} could not be deleted. ${e instanceof ApiError ? e.message : ''} Try again.`.replace('  ', ' '));
    }
  }

  return (
    <>
      <h1 className="view-title">Templates</h1>
      <div className="pane hist-controls">
        <PartyPicker value={partyId} onChange={setPartyId} canCreate={false} />
        <p className="muted small">
          A template is the column mapping of a result you have corrected. Save one from a finished job, and it is applied to the next file of that party before you review it.
        </p>
      </div>

      {actionError && <p className="msg-fail hist-note" role="alert"><Mark kind="fail" />{actionError}</p>}

      {templates.error ? (
        <div className="empty" role="alert">
          <p><Mark kind="fail" />Templates could not be loaded. {templates.error.message}</p>
          <button type="button" className="btn" onClick={() => void templates.refetch()}>Try again</button>
        </div>
      ) : !list ? (
        <p className="empty muted">Loading</p>
      ) : list.length === 0 ? (
        <p className="empty">No saved templates for this party. Open a finished job and choose Save as template.</p>
      ) : (
        <div className="grid-wrap">
          <table className="plain hist">
            <thead>
              <tr><th>Name</th><th>Columns</th><th><span className="sr-only">Actions</span></th></tr>
            </thead>
            <tbody>
              {list.map((t) => (
                <tr key={t.id}>
                  <td className="strong">{t.name}</td>
                  <td>{Object.values(t.mapping).join(', ')}</td>
                  <td className="row-acts">
                    {confirming === t.id ? (
                      <>
                        <span className="small">Delete {t.name}? This cannot be undone.</span>
                        <button type="button" className="link-quiet" onClick={() => void remove(t)}>Yes, delete {t.name}</button>
                        <button type="button" className="link-quiet" onClick={() => setConfirming(null)}>Keep it</button>
                      </>
                    ) : (
                      <button type="button" className="link-quiet" aria-label={`Delete ${t.name}`} onClick={() => setConfirming(t.id)}>Delete</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
