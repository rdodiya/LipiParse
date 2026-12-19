'use client';

import { StateMark } from '@/components/Mark';
import type { Check } from '@/lib/results';

/** "Row 7: balance does not match. Read ..." -> a plain statement and the numbers behind it (DESIGN.md "Check list"). */
const split = (m: string) => {
  const at = m.indexOf('. ');
  return at === -1 ? [m, ''] : [m.slice(0, at), m.slice(at + 2)];
};

/** Failing checks first, each with its mark, statement and numbers; selecting one selects its row. Passing checks last. */
export default function ChecksPanel({ checks, onSelectRow }: { checks: Check[]; onSelectRow?: (row: number) => void }) {
  const sorted = [...checks].sort((a, b) => Number(a.ok) - Number(b.ok));
  if (!sorted.length) return <p className="muted">No checks for this document type.</p>;
  return (
    <ul className="checks">
      {sorted.map((c) => {
        const [title, detail] = split(c.message);
        const body = (
          <>
            <StateMark ok={c.ok} />
            <span>
              <span className="strong chk-title">{title}</span>
              {detail && <span className="muted small chk-detail">{detail}</span>}
            </span>
          </>
        );
        return (
          <li key={c.id} className={c.ok ? 'chk' : 'chk is-fail'}>
            {c.row !== undefined && onSelectRow ? (
              <button type="button" className="chk-btn" onClick={() => onSelectRow(c.row!)}>{body}</button>
            ) : (
              <div className="chk-btn">{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
