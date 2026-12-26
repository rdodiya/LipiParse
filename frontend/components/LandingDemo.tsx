'use client';

import { useEffect, useState } from 'react';
import Icon from '@/components/Icon';
import { formatMoney } from '@/lib/results';

// The one authored animation on the public pages (DESIGN.md Motion rule 10). Sample data only.
// Rows 6 to 8 of the sample statement; row 7's balance was read as 33,630.00, the original line says 33,530.00.
// The visitor compares the row with the original line, and the demo shows the correction the user would make:
// the cell takes the Changed tint and the edit is saved as a new revision. Nothing here claims the app spots the slip.
// On a phone Debit and Credit (class c-dc) are left out, as in the page figure, so the corrected Balance stays on screen.
const FIRST = 6;
const WRONG = 33630;
const RIGHT = 33530;
const SAMPLE = [
  { date: '12 Apr', narration: 'વીજળી બિલ', lang: 'gu', debit: 255, credit: null, balance: 27530 },
  { date: '15 Apr', narration: 'Transfer / Oakwood Traders', lang: 'en', debit: null, credit: 6000, balance: WRONG },
  { date: '18 Apr', narration: 'ચેક ક્લિયરિંગ 004512', lang: 'gu', debit: 1500, credit: null, balance: 32030 },
];
const EDITED = 1;

export default function LandingDemo() {
  const [fixed, setFixed] = useState(false);
  const [run, setRun] = useState(0); // Replay bumps this to start the wait again

  useEffect(() => {
    // Reduced motion: the first view is the end state at once. A Replay still pauses so the first state can be read.
    if (run === 0 && matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setFixed(true);
      return;
    }
    const t = setTimeout(() => setFixed(true), 1200);
    return () => clearTimeout(t);
  }, [run]);

  const rows = SAMPLE.map((r, i) => (i === EDITED && fixed ? { ...r, balance: RIGHT } : r));

  return (
    <div className="card demo" aria-label="Live sample">
      <div className="demo-bar">
        <span className="dots" aria-hidden="true"><span /><span /><span /></span>
        <div className="demo-title grow">
          <span className="strong small">Sample bank statement</span>
          <span className="badge badge-outline">Sample data, not a real statement</span>
        </div>
      </div>
      <div className="demo-body">
        <div>
          <p className="small muted demo-label">Original, row 7</p>
          <div className="doc" aria-label="Original line">
            <div className="doc-line">
              <span>15 Apr</span>
              <span>Transfer / Oakwood Traders</span>
              <span className="doc-gap" />
              <span className="num">6,000.00</span>
              <span className="num">{formatMoney(RIGHT)}</span>
            </div>
          </div>
        </div>

        <div className="card table-wrap demo-grid">
          <table className="grid" aria-label="Sample extracted rows">
            <thead>
              <tr>
                <th className="c-n">#</th>
                <th>Date</th>
                <th>Narration</th>
                <th className="num c-dc">Debit</th>
                <th className="num c-dc">Credit</th>
                <th className="num">Balance</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.date}>
                  <td className="c-n">{FIRST + i}</td>
                  <td>{r.date}</td>
                  <td lang={r.lang}>{r.narration}</td>
                  <td className="num c-dc">{formatMoney(r.debit)}</td>
                  <td className="num c-dc">{formatMoney(r.credit)}</td>
                  <td className={i === EDITED && fixed ? 'num is-changed' : 'num'}>{formatMoney(r.balance)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="demo-foot">
        <p role="status">
          <span key={String(fixed)} className="status-line">
            {fixed ? (
              <><Icon name="save" className="mk" />Row 7 corrected to {formatMoney(RIGHT)}. Saved as revision 2, edited by you.</>
            ) : (
              <><Icon name="eye" className="mk" />Row 7 was read as {formatMoney(WRONG)}. Compare it with the original line.</>
            )}
          </span>
        </p>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => {
            setFixed(false);
            setRun((n) => n + 1);
          }}
        >
          Replay
        </button>
      </div>
    </div>
  );
}
