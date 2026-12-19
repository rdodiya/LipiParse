'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useId, useState } from 'react';
import Mark from '@/components/Mark';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useConfig } from '@/lib/configContext';

interface Settings { keep_history: boolean; drive_connected?: boolean }

const problem = (e: unknown) => (e instanceof ApiError ? e.message : '');

export default function SettingsPage() {
  const { api } = useAuth();
  const driveOffered = !!useConfig()?.drive;
  const queryClient = useQueryClient();
  const { data: settings, error, refetch } = useQuery<Settings, ApiError>({
    queryKey: ['settings'],
    queryFn: () => api.get<Settings>('/me/settings'),
    retry: false,
  });
  const [asking, setAsking] = useState(false); // the 7-day warning is open
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const warnId = useId();

  /** Runs one change and puts the server's answer into the page; on failure nothing changes and the user is told. */
  async function change(run: () => Promise<Partial<Settings> | void>, what: string) {
    setBusy(true);
    setFailure(null);
    try {
      const answer = await run();
      if (answer) queryClient.setQueryData<Settings>(['settings'], (s) => ({ ...s!, ...answer }));
      else await queryClient.invalidateQueries({ queryKey: ['settings'] });
      setAsking(false);
    } catch (e) {
      setFailure(`${what} ${problem(e)} Try again.`.replace('  ', ' '));
    } finally {
      setBusy(false);
    }
  }
  const setKeep = (keep_history: boolean) => change(() => api.put<Settings>('/me/settings', { keep_history }), 'The history setting was not changed.');

  if (error) {
    return (
      <>
        <h1 className="view-title">Settings</h1>
        <div className="empty" role="alert">
          <p><Mark kind="fail" />Settings could not be loaded. {error.message}</p>
          <button type="button" className="btn" onClick={() => void refetch()}>Try again</button>
        </div>
      </>
    );
  }
  if (!settings) {
    return (
      <>
        <h1 className="view-title">Settings</h1>
        <p className="empty muted">Loading</p>
      </>
    );
  }

  return (
    <>
      <h1 className="view-title">Settings</h1>
      <div className="settings-wall">
        <section className="pane" aria-labelledby="set-history">
          <h2 id="set-history" className="pane-h">History</h2>
          <label className="switch">
            <input
              type="checkbox"
              role="switch"
              checked={settings.keep_history}
              disabled={busy}
              onChange={(e) => (e.target.checked ? void setKeep(true) : setAsking(true))}
            />
            <span className="switch-ui" aria-hidden="true" />
            <span>Keep history</span>
            <span className="switch-state" aria-hidden="true">{settings.keep_history ? 'On' : 'Off'}</span>
          </label>
          <p className="muted small" role="status">
            {settings.keep_history
              ? 'Files and results are kept 30 days on our server, then deleted. They are not encrypted at rest. You can delete any job at once from History.'
              : 'History is off. Your files are deleted after 7 days. Switch it back on before then to cancel.'}
          </p>
          {asking && (
            <div className="conflict" role="alertdialog" aria-labelledby={`${warnId}-t`} aria-describedby={`${warnId}-d`}>
              <p id={`${warnId}-t`} className="strong">Turn history off?</p>
              <p id={`${warnId}-d`}>
                Your files, results and search data are kept for 7 days from now, then deleted. After that they cannot be recovered, and turning history on again starts with an empty history. New jobs are deleted by the same 7-day rule. Switch history back on within 7 days to cancel the deletion.
              </p>
              <div className="cta-row">
                <button type="button" className="btn" autoFocus disabled={busy} onClick={() => setAsking(false)}>Keep history on</button>
                <button type="button" className="btn btn-quiet" disabled={busy} onClick={() => void setKeep(false)}>Turn history off</button>
              </div>
            </div>
          )}
        </section>

        <section className="pane" aria-labelledby="set-drive">
          <h2 id="set-drive" className="pane-h">Google Drive</h2>
          {!driveOffered ? (
            <p className="muted">Not available on this service yet. When it is, you can save originals and results to a <span className="mono">LipiParse/</span> folder in your own Drive.</p>
          ) : settings.drive_connected ? (
            <>
              <p><Mark kind="ok" />Connected. Originals and results are saved to a <span className="mono">LipiParse/</span> folder in your Drive when you export.</p>
              <p className="muted small">Disconnecting stops saving. What is already in your Drive stays there, and it is yours.</p>
              <button type="button" className="btn" disabled={busy} onClick={() => void change(async () => void (await api.del('/me/drive')), 'Google Drive could not be disconnected.')}>
                Disconnect Google Drive
              </button>
            </>
          ) : (
            <>
              <p className="muted">Not connected. Connect it to save originals and results to a <span className="mono">LipiParse/</span> folder in your own Drive. LipiParse can only see the files it creates there.</p>
              <button type="button" className="btn" disabled={busy} onClick={() => void change(async () => void (await api.post('/me/drive/connect')), 'Google Drive could not be connected.')}>
                Connect Google Drive
              </button>
            </>
          )}
        </section>
        {failure && <p className="msg-fail" role="alert"><Mark kind="fail" />{failure}</p>}
      </div>
    </>
  );
}
