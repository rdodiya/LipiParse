'use client';

import { useEffect, useState } from 'react';
import Icon from '@/components/Icon';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { saveBlob } from '@/lib/download';
import { previewKind } from '@/lib/preview';

const MAX_TEXT = 200_000; // characters shown; the full file is a download away
const MAX_ROWS = 500;

type Body =
  | { t: 'url'; url: string }
  | { t: 'text'; text: string; cut: boolean }
  | { t: 'rows'; rows: string[][]; cut: boolean };

/** Read-only view of the original upload. Native rendering only: no document content leaves the browser or reaches a log. */
export default function FilePreview({ jobId, fileName, contentType }: { jobId: string; fileName: string; contentType?: string }) {
  const { api } = useAuth();
  const kind = previewKind(fileName);
  // xlsx has no MIT parser here (the result grid, Task 6, shows the data), so only csv is previewed as a table.
  const viewable = kind !== 'none' && !(kind === 'grid' && !/\.csv$/i.test(fileName));
  const [body, setBody] = useState<Body | null>(null);
  const [error, setError] = useState<string | null>(null);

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
      saveBlob(blob, fileName);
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
  return (
    <section className="card orig" aria-label="Original">
      <div className="card-header">
        <div>
          <p className="card-title">Original</p>
          <p className="card-description">Read only. Select a row to find its line.</p>
        </div>
        <button type="button" className="btn btn-ghost btn-sm btn-icon" title="Download" onClick={download}>
          <Icon name="download" /><span className="sr-only">Download {fileName}</span>
        </button>
      </div>
      <div className="doc-wrap">
        <div className="doc" tabIndex={0} aria-busy={viewable && !body && !error}>
          {page}
        </div>
      </div>
    </section>
  );
}
