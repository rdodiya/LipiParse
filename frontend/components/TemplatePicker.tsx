'use client';

import { useQueries } from '@tanstack/react-query';
import { useId } from 'react';
import Mark from '@/components/Mark';
import { useScreen } from '@/components/RequireScreen';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';

interface Template { id: string; name: string; party_id?: string | null }

/**
 * Optional template for the next upload ('' = None). Offers what the core accepts for the chosen party: that party's templates
 * (`GET /templates?party_id=`) and the ones saved with no party (`GET /templates`), which fit any job. Renders nothing when the
 * service does not list the `templates` screen. The query keys match the Templates screen, so its cache is shared.
 */
export default function TemplatePicker({ partyId, value, onChange }: { partyId: string; value: string; onChange: (id: string) => void }) {
  const { api } = useAuth();
  const on = useScreen('templates');
  const selectId = useId();
  const ids = partyId ? [partyId, ''] : [''];
  const results = useQueries({
    queries: ids.map((id) => ({
      queryKey: ['templates', id],
      queryFn: () => api.get<Template[]>('/templates', id ? { party_id: id } : undefined),
      enabled: on,
      retry: false,
    })),
  });
  if (!on) return null;

  const failed = results.find((r) => r.error);
  const loading = results.some((r) => !r.data) && !failed;
  const options = results.flatMap((r, i) => (r.data ?? []).filter((t) => (t.party_id ?? '') === ids[i]).map((t) => ({ ...t, general: !ids[i] && !!partyId })));

  return (
    <div className="party-picker">
      <div className="field">
        <label htmlFor={selectId}>Template</label>
        <select id={selectId} value={value} onChange={(e) => onChange(e.target.value)} disabled={loading}>
          <option value="">None</option>
          {options.map((t) => <option key={t.id} value={t.id}>{t.general ? `${t.name} (any party)` : t.name}</option>)}
        </select>
      </div>
      {failed && (
        <p className="msg-fail small">
          <Mark kind="fail" />{failed.error instanceof ApiError ? failed.error.message : 'Templates could not be loaded.'} Carry on without one, or{' '}
          <button type="button" className="link-quiet" onClick={() => results.forEach((r) => void r.refetch())}>try again</button>.
        </p>
      )}
    </div>
  );
}
