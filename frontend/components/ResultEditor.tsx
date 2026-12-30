'use client';

import { useId, useMemo, useRef, useState, type ReactNode } from 'react';
import ChecksPanel from '@/components/ChecksPanel';
import FindPanel from '@/components/FindPanel';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';
import ResultGrid, { CellInput, script } from '@/components/ResultGrid';
import type { Detail } from '@/lib/results';
import { useFindReplace } from '@/lib/useFindReplace';
import type { ResultEditorState } from '@/lib/useResultEditor';

/** Label and value pairs from the document, before or after the table. Read only (`edit` left out): text, and nothing for an empty
 * group. Editable: a label and a value input per line (Tab moves, Enter commits, Escape abandons), Remove and Add detail.
 * `items` carry their index in the whole list, which is what `edit` and `remove` take. */
function DocDetails({ title, place, items, edit }: {
  title: string;
  place: Detail['place'];
  items: { d: Detail; i: number }[];
  edit?: Pick<ResultEditorState, 'editDetail' | 'addDetail' | 'removeDetail'>;
}) {
  const list = useRef<HTMLUListElement>(null);
  const add = useRef<HTMLButtonElement>(null);
  if (!edit && !items.length) return null;
  if (!edit) {
    return (
      <details className="doc-details" open>
        <summary>{title}</summary>
        <dl tabIndex={0} aria-label={title}>
          {items.map(({ d, i }) => (
            // a line without a label/value pair (the backend puts it in label) spans both columns
            <div key={i}>
              {d.label && d.value ? <><dt>{d.label}</dt><dd>{d.value}</dd></> : <dd className="wide">{d.label || d.value}</dd>}
            </div>
          ))}
        </dl>
      </details>
    );
  }
  return (
    <details className="doc-details" open>
      <summary>{title}</summary>
      {items.length > 0 && (
        <ul className="doc-edit" ref={list}>
          {items.map(({ d, i }, n) => (
            <li key={i}>
              <CellInput label={`${title} label ${n + 1}`} text={d.label} numeric={false} onCommit={(t) => edit.editDetail(i, 'label', t.trim())} lang={script(d.label)} />
              <CellInput label={`${title} value ${n + 1}`} text={d.value} numeric={false} onCommit={(t) => edit.editDetail(i, 'value', t.trim())} lang={script(d.value)} />
              <button type="button" className="btn btn-ghost btn-sm btn-icon" aria-label={`Remove ${title} line ${n + 1}`}
                onClick={() => { edit.removeDetail(i); requestAnimationFrame(() => add.current?.focus()); }}><Icon name="trash" /></button>
            </li>
          ))}
        </ul>
      )}
      <button ref={add} type="button" className="btn btn-ghost btn-sm" aria-label={`Add detail to ${title}`}
        onClick={() => { edit.addDetail(place); requestAnimationFrame(() => list.current?.querySelector<HTMLInputElement>('li:last-child input')?.focus()); }}>
        <Icon name="plus" />Add detail
      </button>
    </details>
  );
}

/** The data side of the job view: status line, grid with search, save and revert, checks, revisions and the toast.
 * Pass it the state from `useResultEditor(jobId)`, so the page can also call `editor.save()` (for example before an export). */
export default function ResultEditor({ editor, readOnly, onSelectRow, footer }: {
  editor: ResultEditorState;
  readOnly?: boolean;
  /** Told whenever a row is selected (by clicking, focusing or from the check list), so a page can show the same line elsewhere. */
  onSelectRow?: (row: number) => void;
  /** Rendered at the foot of the data pane, for example export buttons. */
  footer?: ReactNode;
}) {
  const { result, rows, details, checks, dirty, busy, loadError, conflict, revisions, toast } = editor;
  const [filter, setFilter] = useState('');
  const [selected, setSelected] = useState<number | null>(null);
  const gridRef = useRef<HTMLDivElement>(null);
  const uid = useId();
  const findBtn = useRef<HTMLButtonElement>(null);
  const fr = useFindReplace({ rows, columns: result?.columns ?? [], filter, edit: editor.editMany });
  const closeFind = () => { fr.setOpen(false); findBtn.current?.focus(); };
  const hitKeys = useMemo(() => new Set(fr.hits.map((h) => `${h.row}:${h.field}`)), [fr.hits]);

  if (loadError) {
    return (
      <div className="card empty" role="alert">
        <span className="empty-icon"><Mark kind="fail" /></span>
        <p>{loadError}</p>
        <button type="button" className="btn" disabled={busy} onClick={() => void editor.reload()}>Try again</button>
      </div>
    );
  }
  if (!result) return <p className="card card-content muted" aria-busy="true">Loading the extracted data</p>;

  const inPlace = (place: Detail['place']) => details.map((d, i) => ({ d, i })).filter(({ d }) => d.place === place);
  const detailEdit = readOnly ? undefined : editor;
  const fails = checks.filter((c) => !c.ok && c.row !== undefined).length;
  const status = !checks.length ? '' : fails ? `${fails} ${fails === 1 ? 'row needs' : 'rows need'} review` : 'All rows pass. Ready to export';

  const select = (row: number) => {
    setSelected(row);
    onSelectRow?.(row);
  };

  // From the check list: show the row, select it and put the cursor in the failing cell so it can be fixed at once.
  function goToRow(row: number) {
    setFilter('');
    select(row);
    requestAnimationFrame(() => {
      const tr = gridRef.current?.querySelector<HTMLElement>(`tr[data-row="${row}"]`);
      if (!tr) return;
      const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
      tr.scrollIntoView?.({ behavior: reduce ? 'auto' : 'smooth', block: 'center' });
      tr.querySelector<HTMLInputElement>('td.cell-fail input, input')?.focus({ preventScroll: true });
    });
  }

  return (
    <div className="result-editor">
      <div className="statusbar" role="status">
        <span className="badge rev-pill">Revision {result.revision}{result.edited_by_user ? ', edited by you' : ''}</span>
        {dirty && <span className="badge badge-caution unsaved-pill"><Icon name="pencil" />Unsaved changes</span>}
        {status && (
          <span key={status} className={`status-line ${fails ? 'st-fail' : 'st-ok'}`}>
            <Mark kind={fails ? 'fail' : 'ok'} />{status}
          </span>
        )}
      </div>

      {conflict && (
        <div className="alert alert-destructive conflict" role="alert">
          <p className="alert-title">{conflict}</p>
          <p>Your edits are still here and have not been saved. Reload to see the newer revision (your edits will be dropped), or save yours as a new revision on top of it; the other revision stays in the history.</p>
          <div className="row">
            <button type="button" className="btn btn-sm" disabled={busy} onClick={() => void editor.reload()}>Reload newer revision</button>
            <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => void editor.saveOverLatest()}>Save mine as a new revision</button>
          </div>
        </div>
      )}

      <section className="card data-pane" aria-label="Extracted data">
        <DocDetails title="Document details" place="before" items={inPlace('before')} edit={detailEdit} />
        <div className="toolbar">
          <label className="search">
            <Icon name="search" />
            <span className="sr-only">Search rows</span>
            <input type="search" placeholder="Search rows" value={filter} onChange={(e) => setFilter(e.target.value)} />
          </label>
          <button ref={findBtn} type="button" className="btn btn-ghost" aria-expanded={fr.open} aria-controls={`${uid}-find`}
            onClick={() => (fr.open ? closeFind() : fr.setOpen(true))}>Find and replace</button>
          {!readOnly && (
            <div className="row">
              <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void editor.revert()}><Icon name="undo" />Revert to original</button>
              <button type="button" className="btn" disabled={busy || !!conflict} onClick={() => void editor.save()}><Icon name="save" />Save revision</button>
            </div>
          )}
        </div>
        {fr.open && <div id={`${uid}-find`}><FindPanel fr={fr} columns={result.columns} readOnly={readOnly} busy={busy} onClose={closeFind} /></div>}
        <div ref={gridRef} className="grid-scroll">
          <ResultGrid
            columns={result.columns}
            rows={rows}
            checks={checks}
            baseline={result.rows}
            readOnly={readOnly}
            selectedRow={selected}
            onSelectRow={select}
            onEdit={editor.edit}
            onInvalid={editor.notify}
            filter={filter}
            hits={hitKeys}
            current={fr.current}
          />
        </div>
        <DocDetails title="Text after the table" place="after" items={inPlace('after')} edit={detailEdit} />
        {footer && <div className="data-foot">{footer}</div>}
      </section>

      <div className="side-panels">
        <section className="card" aria-labelledby={`${uid}-chk`}>
          <div className="card-header">
            <div>
              <h2 className="card-title" id={`${uid}-chk`}>Checks</h2>
              {checks.length > 0 && <p className="card-description">{rows.length - fails} of {rows.length} rows pass</p>}
            </div>
          </div>
          <div className="card-content checks-body">
            <ChecksPanel checks={checks} onSelectRow={goToRow} />
          </div>
        </section>
        <section className="card" aria-labelledby={`${uid}-rev`}>
          <div className="card-header">
            <div>
              <h2 className="card-title" id={`${uid}-rev`}>Revisions</h2>
              <p className="card-description">Revision 1 is never overwritten.</p>
            </div>
          </div>
          <div className="card-content checks-body">
            <ol className="revs">
              {dirty && <li className="unsaved"><Icon name="pencil" />Your edits, not saved yet</li>}
              {revisions.map((r) => (
                <li key={r.n}><span className="rev-n">{r.n}</span> <span>{r.label}</span></li>
              ))}
            </ol>
          </div>
        </section>
      </div>

      <div className="toast" data-on={toast.on} role="status" aria-live="polite">{toast.text}</div>
    </div>
  );
}
