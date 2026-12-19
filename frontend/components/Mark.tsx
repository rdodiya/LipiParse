/** A drawn mark, so a state never rests on colour alone: a tick for ok, a cross in a ring for fail. Decorative: the text beside it says the same. */
export default function Mark({ kind }: { kind: 'ok' | 'fail' }) {
  return (
    <span className={`mk mk-${kind}`} aria-hidden="true">
      <svg className="i" viewBox="0 0 16 16">
        {kind === 'ok' ? (
          <path d="M2.5 8.5l3.5 3.5 7.5-8" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        ) : (
          <path d="M3.5 3.5l9 9M12.5 3.5l-9 9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
        )}
      </svg>
    </span>
  );
}

/** A check's mark that can change in place: both marks are drawn and cross-fade (DESIGN.md Motion 1 and 2). Carries its own text for screen readers. */
export function StateMark({ ok }: { ok: boolean }) {
  return (
    <span className="mk-swap" data-ok={ok}>
      <Mark kind="ok" />
      <Mark kind="fail" />
      <span className="sr-only">{ok ? 'Agrees' : 'Needs review'}</span>
    </span>
  );
}
