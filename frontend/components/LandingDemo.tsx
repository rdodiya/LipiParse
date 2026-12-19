'use client';

import { useEffect, useState } from 'react';
import Mark, { StateMark } from '@/components/Mark';
import { formatMoney, runChecks } from '@/lib/results';

// The one authored animation on the public pages (DESIGN.md Motion rule 10). Sample data only.
// Rows 6 to 8 of the sample statement; row 7's balance is misread as 2,13,630.00, the original says 2,13,530.00.
const FIRST = 6;
const WRONG = 213630;
const RIGHT = 213530;
const SAMPLE = [
  { date: '12 Apr', narration: 'વીજળી બિલ', lang: 'gu', debit: 3820, credit: null, balance: 153530 },
  { date: '15 Apr', narration: 'NEFT / Shah Brothers', lang: 'en', debit: null, credit: 60000, balance: WRONG },
  { date: '18 Apr', narration: 'ચેક ક્લિયરિંગ 004512', lang: 'gu', debit: 15000, credit: null, balance: 198530 },
];
const BAD = 1;

export default function LandingDemo() {
  const [fixed, setFixed] = useState(false);
  const [run, setRun] = useState(0); // Replay bumps this to start the 600ms wait again

  useEffect(() => {
    // Reduced motion: the first view is the end state at once. A Replay still pauses so the failing state can be read.
    if (run === 0 && matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setFixed(true);
      return;
    }
    const t = setTimeout(() => setFixed(true), 600);
    return () => clearTimeout(t);
  }, [run]);

  const rows = SAMPLE.map((r, i) => (i === BAD && fixed ? { ...r, balance: RIGHT } : r));
  const failing = new Set(runChecks(rows).filter((c) => !c.ok && c.row !== undefined).map((c) => c.row));

  return (
    <div className="sample pane" aria-label="Live sample">
      <div className="sample-head">
        <p className="strong">Sample bank statement</p>
        <p className="muted small">
          Sample data. Row 7 is misread, then corrected.{' '}
          <button
            type="button"
            className="link-quiet"
            onClick={() => {
              setFixed(false);
              setRun((n) => n + 1);
            }}
          >
            Replay
          </button>
        </p>
      </div>

      <div className="doc doc-strip" aria-label="Original line">
        <div className="doc-line">
          <span>15 Apr</span>
          <span>NEFT / Shah Brothers</span>
          <span className="num">60,000.00</span>
          <span className="num">{formatMoney(RIGHT)}</span>
        </div>
        <p className="doc-note small">Original, row 7</p>
      </div>

      <div className="grid-wrap">
        <table className="grid" aria-label="Sample extracted rows">
          <thead>
            <tr>
              <th className="c-mk"><span className="sr-only">Check</span></th>
              <th className="c-n">#</th>
              <th>Date</th>
              <th>Narration</th>
              <th className="num">Debit</th>
              <th className="num">Credit</th>
              <th className="num">Balance</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => {
              const bad = failing.has(i);
              return (
                <tr key={r.date} className={bad ? 'is-fail' : undefined}>
                  <td className="c-mk"><StateMark ok={!bad} /></td>
                  <td className="c-n">{FIRST + i}</td>
                  <td>{r.date}</td>
                  <td lang={r.lang}>{r.narration}</td>
                  <td className="num">{formatMoney(r.debit)}</td>
                  <td className="num">{formatMoney(r.credit)}</td>
                  <td className={bad ? 'num cell-fail' : 'num'}>{formatMoney(r.balance)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <p className="sample-foot" role="status">
        <span key={String(fixed)} className="status-line">
          {fixed ? (
            <><Mark kind="ok" />Row 7 now agrees with the original.</>
          ) : (
            <><Mark kind="fail" />Row 7: read {formatMoney(WRONG)}. The original says {formatMoney(RIGHT)}.</>
          )}
        </span>
      </p>
    </div>
  );
}
