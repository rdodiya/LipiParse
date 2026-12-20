'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useId, useState } from 'react';
import Mark from '@/components/Mark';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useConfig } from '@/lib/configContext';

interface Settings { keep_history: boolean; drive_connected?: boolean; drive_reconnect_needed?: boolean }
/** What happened with Drive, in words: shown in the Drive pane. `retry` adds a "Try again" button that starts the connection over. */
type DriveNote = { kind: 'ok' | 'fail' | 'info'; text: string; retry?: boolean };

const problem = (e: unknown) => (e instanceof ApiError ? e.message : '');

/** Only Google's own sign-in host is ever navigated to, whatever the service answers. */
function isGoogleAuthorize(url: unknown): url is string {
  try {
    const u = new URL(String(url));
    return u.protocol === 'https:' && u.hostname === 'accounts.google.com' && u.port === '' && !u.username && !u.password;
  } catch {
    return false;
  }
}

function DriveNoteView({ note, onRetry, busy }: { note: DriveNote; onRetry: () => void; busy: boolean }) {
  return (
    <div role={note.kind === 'fail' ? 'alert' : 'status'}>
      <p className={note.kind === 'fail' ? 'msg-fail' : undefined}>
        {note.kind !== 'info' && <Mark kind={note.kind} />}{note.text}
      </p>
      {note.retry && <button type="button" className="btn" disabled={busy} onClick={onRetry}>Try again</button>}
    </div>
  );
}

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
  const [note, setNote] = useState<DriveNote | null>(null);
  const [wipe, setWipe] = useState(false); // "also delete my files from this service" is ticked
  const [wiping, setWiping] = useState(false); // and the confirmation is open
  const warnId = useId();

  // Google sends the browser back here as ?code=&state= (or ?error=access_denied). The address is cleaned at once, so a
  // refresh or a copied link never replays the single-use code, and neither value is kept, shown or logged.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const code = params.get('code');
    const state = params.get('state');
    const denied = params.get('error');
    if (!(code && state) && !denied) return;
    window.history.replaceState(window.history.state, '', window.location.pathname);
    if (!driveOffered) return;
    if (denied) {
      setNote({ kind: 'info', text: denied === 'access_denied' ? 'Drive connection was cancelled. Nothing was changed.' : 'Google did not connect Drive. Nothing was changed.' });
      return;
    }
    api
      .post('/me/drive/callback', { code, state })
      .then(async () => {
        setNote({ kind: 'ok', text: 'Google Drive is connected.' });
        // The first load of settings may still be in flight, started before the connection existed. Drop it and ask again.
        await queryClient.cancelQueries({ queryKey: ['settings'] });
        await queryClient.invalidateQueries({ queryKey: ['settings'] });
      })
      .catch((e) => setNote({ kind: 'fail', text: `Google Drive could not be connected. ${problem(e)}`.trim(), retry: true }));
    // Once, on arrival. A second run (React strict mode) finds the address already clean.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /** Asks the core for Google's consent address and goes there. Nothing else is ever opened. */
  async function connect() {
    setBusy(true);
    setFailure(null);
    setNote(null);
    try {
      const { authorize_url } = await api.post<{ authorize_url?: string }>('/me/drive/connect');
      if (!isGoogleAuthorize(authorize_url)) throw new Error('unexpected address');
      window.location.assign(authorize_url); // the page is left; the button stays disabled until it is
    } catch (e) {
      setFailure(`Google Drive could not be connected. ${e instanceof ApiError ? e.message : 'The service sent an unexpected address, so nothing was opened.'} Try again.`);
      setBusy(false);
    }
  }

  async function disconnect() {
    const deleteCopies = wipe;
    setBusy(true);
    setFailure(null);
    setNote(null);
    try {
      const answer = await api.post<{ deleted_jobs?: number }>('/me/drive/disconnect', { delete_server_copies: deleteCopies });
      await queryClient.invalidateQueries({ queryKey: ['settings'] });
      if (deleteCopies) await queryClient.invalidateQueries({ queryKey: ['jobs'] });
      const n = answer?.deleted_jobs ?? 0;
      setNote({
        kind: 'ok',
        text: deleteCopies
          ? `Google Drive is disconnected. ${n} ${n === 1 ? 'job was' : 'jobs were'} deleted from this service. What is in your Drive stays there.`
          : 'Google Drive is disconnected. What is in your Drive stays there.',
      });
      setWipe(false);
      setWiping(false);
    } catch (e) {
      setFailure(`Google Drive could not be disconnected. ${problem(e)} Try again.`.replace('  ', ' '));
    } finally {
      setBusy(false);
    }
  }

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
              {note && <DriveNoteView note={note} onRetry={() => void connect()} busy={busy} />}
              <p><Mark kind="ok" />Connected. Originals and results are saved to a <span className="mono">LipiParse/</span> folder in your Drive when you export.</p>
              <p className="muted small">Disconnecting stops saving. What is already in your Drive stays there, and it is yours.</p>
              <label className="check">
                <input type="checkbox" checked={wipe} disabled={busy} onChange={(e) => { setWipe(e.target.checked); setWiping(false); }} />
                <span>Also delete my files from this service</span>
              </label>
              {wipe && <p className="muted small">Deletes your jobs stored here: originals, results and search data. Copies already in your Drive are not touched.</p>}
              <button type="button" className="btn" disabled={busy} onClick={() => (wipe ? setWiping(true) : void disconnect())}>
                Disconnect Google Drive
              </button>
              {wiping && (
                <div className="conflict" role="alertdialog" aria-labelledby={`${warnId}-dt`}>
                  <p id={`${warnId}-dt`} className="strong">Delete your files from this service?</p>
                  <p>Every job you have uploaded here, with its results, is deleted now. It cannot be recovered. Your Google Drive copies stay.</p>
                  <div className="cta-row">
                    <button type="button" className="btn" autoFocus disabled={busy} onClick={() => setWiping(false)}>Cancel</button>
                    <button type="button" className="btn btn-quiet" disabled={busy} onClick={() => void disconnect()}>Disconnect and delete my files</button>
                  </div>
                </div>
              )}
            </>
          ) : (
            <>
              {note && <DriveNoteView note={note} onRetry={() => void connect()} busy={busy} />}
              {settings.drive_reconnect_needed ? (
                <>
                  <p role="status"><Mark kind="fail" />Google Drive stopped working, so new files are not being saved. Reconnect to start saving again. Files already in your Drive are not affected.</p>
                  <button type="button" className="btn" disabled={busy} onClick={() => void connect()}>Reconnect Drive</button>
                </>
              ) : (
                <>
                  <p className="muted">Not connected. Connect it to save originals and results to a <span className="mono">LipiParse/</span> folder in your own Drive. LipiParse can only see the files it creates there.</p>
                  <button type="button" className="btn" disabled={busy} onClick={() => void connect()}>Connect Google Drive</button>
                </>
              )}
            </>
          )}
        </section>
        {failure && <p className="msg-fail" role="alert"><Mark kind="fail" />{failure}</p>}
      </div>
    </>
  );
}
