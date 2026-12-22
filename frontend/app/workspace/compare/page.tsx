'use client';

import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { useId, useState } from 'react';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';
import RequireScreen, { PlansLink } from '@/components/RequireScreen';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { formatMoney } from '@/lib/results';
import type { Job } from '@/lib/useJobPoll';

interface Entry { date: string; narration: string; amount: number }
interface Differs { date: string; narration: string; amount_1: number; amount_2: number }
interface Comparison {
  matched: Entry[];
  only_in_1: Entry[];
  only_in_2: Entry[];
  amount_differs: Differs[];
  /** The two ledgers cover different periods, so most entries will not match. */
  period_mismatch?: boolean;
}

const lang = (s: string) => (/[઀-૿]/.test(s) ? 'gu' : /[ऀ-ॿ]/.test(s) ? 'hi' : undefined);

export default function ComparePage() {
  return (
    <RequireScreen name="compare">
      <Compare />
    </RequireScreen>
  );
}

function Compare() {
  const { api } = useAuth();
  const [first, setFirst] = useState('');
  const [second, setSecond] = useState('');
  const [result, setResult] = useState<Comparison | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const firstId = useId();
  const secondId = useId();

  const jobs = useQuery<Job[], ApiError>({ queryKey: ['jobs'], queryFn: () => api.get<Job[]>('/jobs'), retry: false });
  const done = jobs.data?.filter((j) => j.status === 'done');
  const same = first !== '' && first === second;

  // Changing a choice clears the result: it would no longer describe the two files shown.
  const choose = (set: (id: string) => void) => (id: string) => {
    set(id);
    setResult(null);
    setError(null);
  };

  async function run() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.post<Comparison>('/compare', { job_id_1: first, job_id_2: second }));
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError('http_error', 'The comparison failed.', true, 0));
    } finally {
      setBusy(false);
    }
  }

  const options = (
    <>
      <option value="">Choose a ledger</option>
      {done?.map((j) => <option key={j.id} value={j.id}>{j.name ?? `Job ${j.id}`}</option>)}
    </>
  );

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Compare ledgers</h1>
          <p>Choose your ledger and the other party&rsquo;s. Entries are matched by date and amount and sorted into four lists.</p>
        </div>
      </div>

      {jobs.error ? (
        <div className="card empty" role="alert">
          <span className="empty-icon"><Mark kind="fail" /></span>
          <p>Your files could not be loaded. {jobs.error.message}</p>
          <button type="button" className="btn" onClick={() => void jobs.refetch()}>Try again</button>
        </div>
      ) : !done ? (
        <p className="loading">Loading</p>
      ) : done.length < 2 ? (
        <div className="card empty">
          <span className="empty-icon"><Icon name="compare" /></span>
          <p>
            You need two finished files to compare. <Link className="link" href="/workspace/">Upload</Link> both ledgers first.
          </p>
        </div>
      ) : (
        <div className="card cmp-pick">
          <div className="field">
            <label htmlFor={firstId}>Ledger 1</label>
            <select id={firstId} value={first} onChange={(e) => choose(setFirst)(e.target.value)}>{options}</select>
          </div>
          <div className="field">
            <label htmlFor={secondId}>Ledger 2</label>
            <select id={secondId} value={second} onChange={(e) => choose(setSecond)(e.target.value)}>{options}</select>
          </div>
          <button type="button" className="btn btn-primary" disabled={!first || !second || same || busy} onClick={() => void run()}><Icon name="compare" />Compare</button>
          {same && <p className="msg-fail"><Mark kind="fail" />Choose two different ledgers.</p>}
        </div>
      )}

      {busy && <p className="loading" role="status">Comparing</p>}
      {error && (
        <p className="msg-fail" role="alert">
          <Mark kind="fail" />{error.message}{error.code === 'trial_exhausted' && <PlansLink />}
        </p>
      )}
      {result && <Result result={result} />}
    </>
  );
}

/** Four groups, each told apart by its label and count (and a tick or cross where one applies), never by colour. */
function Result({ result }: { result: Comparison }) {
  const base = useId();
  const groups = [
    { key: 'matched', title: 'Matched', mark: 'ok' as const, rows: result.matched, differs: false },
    { key: 'only_in_1', title: 'Only in ledger 1', rows: result.only_in_1, differs: false },
    { key: 'only_in_2', title: 'Only in ledger 2', rows: result.only_in_2, differs: false },
    { key: 'amount_differs', title: 'Amount differs', mark: 'fail' as const, rows: result.amount_differs, differs: true },
  ];

  return (
    <section className="compare" aria-label="Comparison result">
      {result.period_mismatch && (
        <div className="alert alert-warning" role="alert">
          <p><strong className="alert-title">Warning: different periods.</strong> These two ledgers cover different periods, so many entries will appear under only in one ledger. Check that you chose the right two files.</p>
        </div>
      )}
      <div className="tiles">
        {groups.map((g) => (
          <div className="card tile" key={g.key} aria-hidden="true">
            <p className="n">{g.rows.length}</p>
            <p>{g.mark && <Mark kind={g.mark} />}{g.title}</p>
          </div>
        ))}
      </div>
      {groups.map((g) => {
        const id = `${base}-${g.key}`;
        return (
          <section className="card" key={g.key} aria-labelledby={id}>
            <div className="card-header">
              <h2 className="card-title" id={id}>
                {g.mark && <Mark kind={g.mark} />}{g.title} <span className="muted">({g.rows.length})</span>
              </h2>
            </div>
            {g.rows.length === 0 ? (
              <p className="card-content small muted">None in this group.</p>
            ) : (
              <div className="table-wrap card-content">
                <table className="table" aria-labelledby={id}>
                  <thead>
                    <tr>
                      <th>Date</th><th>Narration</th>
                      {g.differs ? <><th className="num">Ledger 1 amount</th><th className="num">Ledger 2 amount</th></> : <th className="num">Amount</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {(g.rows as (Entry & Differs)[]).map((r, i) => (
                      <tr key={i}>
                        <td>{r.date}</td>
                        <td lang={lang(r.narration)}>{r.narration}</td>
                        {g.differs ? (
                          <><td className="num">{formatMoney(r.amount_1)}</td><td className="num">{formatMoney(r.amount_2)}</td></>
                        ) : (
                          <td className="num">{formatMoney(r.amount)}</td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        );
      })}
    </section>
  );
}
