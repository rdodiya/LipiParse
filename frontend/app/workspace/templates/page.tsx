'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import Icon from '@/components/Icon';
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
      <div className="page-head">
        <div>
          <h1>Templates</h1>
          <p>A template is the column mapping of a result you have corrected. Save one from a finished job, and it is applied to the next file of that party before you review it.</p>
        </div>
      </div>
      <div className="card filters filters-1 mb">
        <PartyPicker value={partyId} onChange={setPartyId} canCreate={false} />
      </div>

      {actionError && <p className="msg-fail mb" role="alert"><Mark kind="fail" />{actionError}</p>}

      {templates.error ? (
        <div className="card empty" role="alert">
          <span className="empty-icon"><Mark kind="fail" /></span>
          <p>Templates could not be loaded. {templates.error.message}</p>
          <button type="button" className="btn" onClick={() => void templates.refetch()}>Try again</button>
        </div>
      ) : !list ? (
        <p className="loading">Loading</p>
      ) : list.length === 0 ? (
        <div className="card empty">
          <span className="empty-icon"><Icon name="templates" /></span>
          <p>No saved templates for this party. Open a finished job and choose Save as template.</p>
        </div>
      ) : (
        <div className="card table-wrap">
          <table className="table hist">
            <thead>
              <tr><th>Name</th><th>Columns</th><th><span className="sr-only">Actions</span></th></tr>
            </thead>
            <tbody>
              {list.map((t) => (
                <tr key={t.id}>
                  <td className="strong">{t.name}</td>
                  <td>
                    <span className="row" style={{ gap: 4 }}>
                      {Object.values(t.mapping).map((h, i) => <span key={i} className="badge badge-outline">{h}</span>)}
                    </span>
                  </td>
                  <td className="row-acts">
                    {confirming === t.id ? (
                      <span className="confirm-cell">
                        <span className="small">Delete {t.name}? This cannot be undone.</span>
                        <button type="button" className="btn btn-destructive btn-sm" onClick={() => void remove(t)}>Yes, delete {t.name}</button>
                        <button type="button" className="btn btn-ghost btn-sm" autoFocus onClick={() => setConfirming(null)}>Keep it</button>
                      </span>
                    ) : (
                      <button type="button" className="btn btn-ghost btn-sm" aria-label={`Delete ${t.name}`} onClick={() => setConfirming(t.id)}><Icon name="trash" />Delete</button>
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
