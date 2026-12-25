'use client';

import type { KeyboardEvent } from 'react';
import Icon from '@/components/Icon';
import type { FindReplaceState } from '@/lib/useFindReplace';

/** Find and replace for the grid: Enter in Find goes to the next match (Shift+Enter the previous), Enter in Replace with replaces
 * the current one, Escape closes. Replace and Replace all are left out when the editor is read-only. */
export default function FindPanel({ fr, columns, readOnly, busy, onClose }: {
  fr: FindReplaceState;
  columns: { field: string; header: string }[];
  readOnly?: boolean;
  busy?: boolean;
  onClose: () => void;
}) {
  const none = !fr.hits.length;
  const keys = (e: KeyboardEvent, enter: () => void, shiftEnter = enter) => {
    if (e.key === 'Enter') { e.preventDefault(); (e.shiftKey ? shiftEnter : enter)(); }
    if (e.key === 'Escape') { e.preventDefault(); onClose(); }
  };
  return (
    <div className="find-panel" role="search" aria-label="Find and replace">
      <div className="find-fields">
        <div className="field">
          <label htmlFor="fr-find">Find</label>
          <input id="fr-find" type="text" autoFocus autoComplete="off" spellCheck={false} value={fr.find}
            onChange={(e) => fr.setFind(e.target.value)} onKeyDown={(e) => keys(e, fr.next, fr.prev)} />
        </div>
        {!readOnly && (
          <div className="field">
            <label htmlFor="fr-repl">Replace with</label>
            <input id="fr-repl" type="text" autoComplete="off" spellCheck={false} value={fr.repl}
              onChange={(e) => fr.setRepl(e.target.value)} onKeyDown={(e) => keys(e, fr.replaceOne)} />
          </div>
        )}
        <div className="field">
          <label htmlFor="fr-in">In</label>
          <select id="fr-in" value={fr.field} onChange={(e) => fr.setField(e.target.value)}>
            <option value="">All columns</option>
            {columns.map((c) => <option key={c.field} value={c.field}>{c.header}</option>)}
          </select>
        </div>
        <label className="find-case">
          <input type="checkbox" checked={fr.matchCase} onChange={(e) => fr.setMatchCase(e.target.checked)} />
          Match case
        </label>
      </div>
      <div className="row">
        <button type="button" className="btn btn-sm btn-ghost" disabled={none} onClick={fr.prev}>Previous</button>
        <button type="button" className="btn btn-sm btn-ghost" disabled={none} onClick={fr.next}>Next</button>
        {!readOnly && (
          <>
            <button type="button" className="btn btn-sm" disabled={none || busy} onClick={fr.replaceOne}>Replace</button>
            <button type="button" className="btn btn-sm" disabled={none || busy} onClick={fr.replaceAll}>Replace all</button>
            <button type="button" className="btn btn-sm btn-ghost" disabled={!fr.canUndo} onClick={fr.undoReplace}><Icon name="undo" />Undo replace</button>
          </>
        )}
        <button type="button" className="btn btn-sm btn-ghost btn-icon" aria-label="Close find and replace" onClick={onClose}><Icon name="x" /></button>
      </div>
      <p className="find-status" role="status">{fr.note} {fr.summary}</p>
      <p className="find-scope">
        {fr.filtered
          ? `Only the ${fr.shownCount} of ${fr.rowCount} rows shown by the search box are searched and changed.`
          : `All ${fr.rowCount} rows are searched. The search box limits Find and Replace to the rows it shows.`}
        {' '}Document details are not searched.
      </p>
    </div>
  );
}
