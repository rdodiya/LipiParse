'use client';

import { useEffect, useRef, useState } from 'react';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { previewKind } from '@/lib/preview';

const MAX_TEXT = 200_000; // characters shown; the full file is a download away
const MAX_ROWS = 500;

type Body =
  | { t: 'url'; url: string }
  | { t: 'text'; text: string; cut: boolean }
  | { t: 'rows'; rows: string[][]; cut: boolean }
  | { t: 'docx' };

/** Read-only view of the original upload. Native rendering only: no document content leaves the browser or reaches a log. */
export default function FilePreview({ jobId, fileName, contentType }: { jobId: string; fileName: string; contentType?: string }) {
  const { api } = useAuth();
  const kind = previewKind(fileName);
  // xlsx has no MIT parser here (the result grid, Task 6, shows the data), so only csv is previewed as a table.
  const viewable = kind !== 'none' && !(kind === 'grid' && !/\.csv$/i.test(fileName));
  const [body, setBody] = useState<Body | null>(null);
  const [error, setError] = useState<string | null>(null);
  const docx = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!viewable) return;
    let off = false;
    let url: string | null = null;
    setBody(null);
    setError(null);
    (async () => {
      const blob = await api.blob(`/jobs/${encodeURIComponent(jobId)}/file`);
      if (off) return;
      if (kind === 'pdf' || kind === 'image') {
        // Retype the blob: the browser needs a real type to render it, not the download type.
        const type = kind === 'pdf' ? 'application/pdf' : contentType || blob.type;
        url = URL.createObjectURL(new Blob([blob], { type }));
        setBody({ t: 'url', url });
      } else if (kind === 'text') {
        const text = await blob.text();
        if (!off) setBody({ t: 'text', text: text.slice(0, MAX_TEXT), cut: text.length > MAX_TEXT });
      } else if (kind === 'grid') {
        const [{ default: Papa }, text] = await Promise.all([import('papaparse'), blob.text()]);
        const rows = Papa.parse<string[]>(text, { skipEmptyLines: true }).data;
        if (!off) setBody({ t: 'rows', rows: rows.slice(0, MAX_ROWS + 1), cut: rows.length > MAX_ROWS + 1 });
      } else if (kind === 'docx') {
        const { renderAsync } = await import('docx-preview');
        if (off || !docx.current) return;
        docx.current.replaceChildren();
        await renderAsync(blob, docx.current, undefined, { inWrapper: false, useBase64URL: true });
        if (!off) setBody({ t: 'docx' });
      }
    })().catch((e: unknown) => {
      if (!off) setError(e instanceof ApiError ? e.message : 'This file could not be previewed. You can still download it.');
    });
    return () => {
      off = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [api, jobId, kind, viewable, fileName, contentType]);

  async function download() {
    try {
      const blob = await api.blob(`/jobs/${encodeURIComponent(jobId)}/file`);
      const href = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = href;
      a.download = fileName;
      a.click();
      URL.revokeObjectURL(href);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The file could not be downloaded.');
    }
  }

  const label = `Original: ${fileName}`;
  let page;
  if (!viewable) {
    page = <p>No preview, download only.</p>;
  } else if (error) {
    page = <p role="alert">{error}</p>;
  } else if (kind === 'docx') {
    page = <div ref={docx} className="doc-docx" aria-label={label} />;
  } else if (!body) {
    page = <p className="doc-note">Loading the original</p>;
  } else if (body.t === 'url') {
    page = kind === 'pdf'
      ? <iframe className="doc-frame" src={body.url} title={label} />
      : <img className="doc-img" src={body.url} alt={label} />;
  } else if (body.t === 'text') {
    page = (
      <>
        <pre className="doc-text" aria-label={label}>{body.text}</pre>
        {body.cut && <p className="doc-note">Showing the start of the file. Download it to see the rest.</p>}
      </>
    );
  } else if (body.t === 'rows') {
    const [head = [], ...rows] = body.rows;
    page = (
      <>
        <table className="doc-table" aria-label={label}>
          <thead><tr>{head.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
        </table>
        {body.cut && <p className="doc-note">Showing the first {MAX_ROWS} rows. Download the file to see the rest.</p>}
      </>
    );
  }
  // For docx the container must exist before the render starts, so it is in `page` above while loading too.
  const loadingDocx = kind === 'docx' && !body && !error;

  return (
    <section className="pane orig" aria-label="Original">
      <div className="pane-title"><p className="strong">Original</p><p className="muted small">Read only</p></div>
      <div className="doc" tabIndex={0} aria-busy={viewable && !body && !error}>
        {loadingDocx && <p className="doc-note">Loading the original</p>}
        {page}
      </div>
      <button type="button" className="btn btn-quiet" onClick={download}>Download {fileName}</button>
    </section>
  );
}
