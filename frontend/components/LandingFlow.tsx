import type { CSSProperties, ReactNode } from 'react';
import Icon, { type IconName } from '@/components/Icon';
import Mark from '@/components/Mark';
import { BASE_PATH } from '@/lib/site';

// The landing's "How a job runs" walk-through and the "whole page, not just the rows" figure (DESIGN.md Motion 11 and 12).
// Server components with no script: components/Reveal.tsx animates them, and without it everything is visible.
// The screenshots in public/landing/ are crops of the real app on made-up data (mock core), one per theme.
// Nothing here claims the app checks balances or totals: it shows the original beside the rows, editing and revisions.

export const SAMPLE_LABEL = 'Sample data, not a real statement';

type ShotProps = { name: string; w: number; h: number; alt: string; className?: string; mobile?: { w: number; h: number } };

/** A crop of the app, in the current theme, with an optional narrower crop for phones. The other theme's picture is
 * display:none, so the lazy browser never fetches it. */
function Shot({ name, w, h, alt, className = '', mobile }: ShotProps) {
  const src = (mode: string, m = '') => `${BASE_PATH}/landing/${name}${m}-${mode}.webp`;
  const pic = (mode: string) => (
    <picture className={`only-${mode}`}>
      {mobile && <source media="(max-width: 640px)" srcSet={src(mode, '-m')} width={mobile.w} height={mobile.h} />}
      <img src={src(mode)} width={w} height={h} alt={alt} loading="lazy" decoding="async" />
    </picture>
  );
  return <div className={`shot ${className}`.trim()}>{pic('light')}{pic('dark')}</div>;
}

/** A made-up export, drawn in HTML so it follows the theme: the same rows, Gujarati and Hindi kept in their script. */
function Sheet() {
  const rows: [string, string, string | null, string, string][] = [
    ['09 Apr', 'Transfer / ग्राहक भुगतान', 'hi', '2,730.00', '27,785.00'],
    ['12 Apr', 'વીજળી બિલ', 'gu', '', '27,530.00'],
    ['15 Apr', 'Transfer / Oakwood Traders', null, '6,000.00', '33,530.00'],
  ];
  return (
    <div className="xl" role="img" aria-label={`The exported Excel sheet: the same rows, with Gujarati and Hindi narrations in their own script. ${SAMPLE_LABEL}.`}>
      <div className="xl-bar" aria-hidden="true"><Icon name="file" /><span className="grow">april-statement.xlsx</span><span className="sample-tag">{SAMPLE_LABEL}</span></div>
      <table aria-hidden="true">
        <thead><tr><th /><th>A</th><th>B</th><th>C</th><th>D</th></tr></thead>
        <tbody>
          <tr className="xl-head"><th>1</th><td>Date</td><td>Narration</td><td className="num">Credit</td><td className="num">Balance</td></tr>
          {rows.map(([d, n, lang, c, b], i) => (
            <tr key={d}><th>{i + 2}</th><td>{d}</td><td lang={lang ?? undefined}>{n}</td><td className="num">{c}</td><td className="num">{b}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Step 2, drawn in HTML so it stays readable at any width and follows the theme: three lines of an original statement,
 * the one for row 7 marked, above the rows read from it with row 7 selected. Same made-up rows as the demo. Debit and Credit
 * (class c-dc) are dropped on a phone. It claims no check: it only puts the line next to the row. */
function Preview() {
  type R = [string, string, string | null, string, string, string];
  const rows: R[] = [
    ['6', '12 Apr', 'gu', 'વીજળી બિલ', '255.00', '27,530.00'],
    ['7', '15 Apr', null, 'Transfer / Oakwood Traders', '', '33,630.00'], // read as 33,630.00; the original line says 33,530.00
    ['8', '18 Apr', 'gu', 'ચેક ક્લિયરિંગ 004512', '1,500.00', '32,030.00'],
  ];
  const lines: R[] = rows.map((r) => (r[0] === '7' ? [r[0], r[1], r[2], r[3], r[4], '33,530.00'] : r));
  return (
    <div className="pv card" role="img" aria-label={`The preview: three lines of the original statement, with the line for row 7 marked, above the rows read from them, with row 7 selected. ${SAMPLE_LABEL}.`}>
      <div className="xl-bar pv-bar" aria-hidden="true"><span className="grow">Preview</span><span className="sample-tag">{SAMPLE_LABEL}</span></div>
      <div className="pv-body" aria-hidden="true">
        <p className="small muted">Original</p>
        <div className="doc">
          {lines.map(([n, d, lang, text, debit, bal]) => (
            <div key={n} className={`doc-line${n === '7' ? ' is-line' : ''}`}>
              <span>{d}</span><span lang={lang ?? undefined}>{text}</span><span className="num c-dc">{debit}</span><span className="num c-dc">{n === '7' ? '6,000.00' : ''}</span><span className="num">{bal}</span>
            </div>
          ))}
        </div>
        <p className="small muted">Rows read from it</p>
        <table className="grid">
          <thead><tr><th className="c-n">#</th><th>Date</th><th>Narration</th><th className="num c-dc">Debit</th><th className="num c-dc">Credit</th><th className="num">Balance</th></tr></thead>
          <tbody>
            {rows.map(([n, d, lang, text, debit, bal]) => (
              <tr key={n} className={n === '7' ? 'is-sel' : undefined}>
                <td className="c-n">{n}</td><td>{d}</td><td lang={lang ?? undefined}>{text}</td>
                <td className="num c-dc">{debit}</td><td className="num c-dc">{n === '7' ? '6,000.00' : ''}</td><td className="num">{bal}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

type Step = { title: string; icon: IconName; text: string; proof: string; fig: ReactNode };

const STEPS: Step[] = [
  {
    title: 'Upload',
    icon: 'upload',
    text: 'Drop in a PDF, a scan, a phone photo or a Word file. A locked PDF asks for its password once, and the password is never stored.',
    proof: 'PDF, JPG, PNG, TIFF and Word (.docx)',
    fig: <Shot name="upload" w={796} h={486} className="shot-sm" alt="The upload box: drop a PDF, image or Word file here, or choose a file. PDF, JPG, PNG, TIFF and DOCX are listed." />,
  },
  {
    title: 'Preview',
    icon: 'eye',
    text: 'Your original sits beside the extracted rows, so you can read one against the other. Select a row to find its line.',
    proof: 'The original and the rows, side by side',
    fig: <Preview />,
  },
  {
    title: 'Edit and search',
    icon: 'pencil',
    text: 'Type over any value that was read wrong; the changed cell stays tinted until you save. Every save is a new revision, so the original reading is never overwritten. Search finds words inside any job from the last 30 days, in any script.',
    proof: 'Revision 2, edited by you',
    fig: (
      <>
        <Shot name="edit" w={1280} h={713} mobile={{ w: 884, h: 668 }} alt="Row 7's balance typed over and tinted as changed, with an Unsaved changes badge and the Save revision button." />
        <Shot name="search" w={1280} h={479} mobile={{ w: 784, h: 660 }} className="shot-sub" alt="History and search: a Gujarati word found inside a statement, row 2." />
      </>
    ),
  },
  {
    title: 'Export',
    icon: 'download',
    text: 'Excel, CSV or Markdown, from the latest saved revision. Monetary columns export as numbers in Excel so totals sum directly; Gujarati and Hindi narrations stay in their own script.',
    proof: 'Nothing is exported until you have seen it',
    fig: (
      <>
        <Shot name="export" w={1280} h={82} mobile={{ w: 732, h: 168 }} alt="Export buttons: Excel, CSV and Markdown, from the latest saved revision." />
        <Sheet />
      </>
    ),
  },
];

/** The connector from one step's picture to the next one's: a dashed curve that draws itself in (right to left, then left to right). */
function Link({ rtl }: { rtl: boolean }) {
  const d = rtl ? 'M760 4 C 760 52, 260 30, 240 72' : 'M240 4 C 240 52, 740 30, 760 72';
  const head = rtl ? 'M228 62 L240 74 L252 63' : 'M748 63 L760 74 L772 62';
  return (
    <svg className={`flow-link${rtl ? ' is-rtl' : ''}`} viewBox="0 0 1000 80" preserveAspectRatio="none" aria-hidden="true">
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="6 6" vectorEffect="non-scaling-stroke" />
      <path d={head} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export function HowItRuns() {
  return (
    <ol className="flow">
      {STEPS.map((s, i) => (
        <li key={s.title} className="flow-step">
          <div className="flow-text">
            <span className="flow-n" aria-hidden="true">{i + 1}</span>
            <h3><span className="sr-only">Step {i + 1}: </span>{s.title}</h3>
            <p>{s.text}</p>
            <p className="flow-proof"><Mark kind="ok" />{s.proof}</p>
          </div>
          <div className={`flow-fig${i === 2 ? ' has-sub' : ''}`}>
            <span className="shot-badge" aria-hidden="true"><Icon name={s.icon} /></span>
            {s.fig}
          </div>
          {i < STEPS.length - 1 && <Link rtl={i % 2 === 0} />}
        </li>
      ))}
    </ol>
  );
}

// "The whole page, not just the rows": an invented bank, account holder and transactions, laid out like a typical bank statement.
// The page is drawn in four marked parts, in the order backend/modules/export_xlsx/service.py writes them: pictures first, the
// details above the table (label | value), the table, then the details after it; one empty row between two parts. The same four
// numbers sit in the gutter of the drawn sheet. Pictures are in the Excel file only; the editor shows the details, not the pictures.
// Amounts stay under 100,000 so they group the same way in every locale.
type Txn = { date: string; lines: string[]; lang?: string; dr: string; cr: string; bal: string };
const TXNS: Txn[] = [
  { date: '02-04-26', lines: ['CARD 4821/', 'Northwind Grocers/', 'groceries'], dr: '1,250.00', cr: '', bal: '48,750.00' },
  { date: '04-04-26', lines: ['TRANSFER CR-Oakwood', 'Traders-Invoice 2231', 'April supply'], dr: '', cr: '6,000.00', bal: '54,750.00' },
  { date: '10-04-26', lines: ['ભાડું દુકાન નં. 4/', 'Rent April'], lang: 'gu', dr: '1,800.00', cr: '', bal: '52,950.00' },
  { date: '15-04-26', lines: ['TRANSFER/ग्राहक भुगतान/', 'Order 7781'], lang: 'hi', dr: '', cr: '2,730.00', bal: '55,680.00' },
];
const BANK = 'Harbor Sample Bank';
const DETAILS: [string, string][] = [['Account holder', 'Alex J. Morgan'], ['Account no.', 'XXXXXX7342'], ['Address', '12 Sample Street, Riverside']];
const FOOTER = 'Computer-generated, no signature required.';
const ZONES = ['Picture', 'Details above', 'Table', 'Text after'];
const desc = (t: Txn) => t.lines.join(' ').replace(/\/ /g, '/');

/** One Excel row of the drawn sheet. `i` is the part it belongs to (0 to 3), which sets when it slides in.
 * `tag` is the part's number in the gutter: [number, rows it spans], or 'empty' for an empty row between parts. */
type XRow = { i: number; kind: 'pic' | 'pic2' | 'blank' | 'text' | 'head' | 'txn'; cells?: string[]; lang?: string; tag?: [number, number] | 'empty' };
const XROWS: XRow[] = [
  { i: 0, kind: 'pic', tag: [1, 2] }, { i: 0, kind: 'pic2' },
  { i: 1, kind: 'blank', tag: 'empty' },
  { i: 1, kind: 'text', cells: [BANK], tag: [2, 4] },
  ...DETAILS.map(([l, v]): XRow => ({ i: 1, kind: 'text', cells: [l, v] })),
  { i: 2, kind: 'blank', tag: 'empty' },
  { i: 2, kind: 'head', cells: ['Date', 'Description', 'Debit', 'Credit', 'Balance'], tag: [3, 5] },
  ...TXNS.map((t): XRow => ({ i: 2, kind: 'txn', cells: [t.date, desc(t), t.dr, t.cr, t.bal], lang: t.lang })),
  { i: 3, kind: 'blank', tag: 'empty' },
  { i: 3, kind: 'text', cells: [FOOTER], tag: [4, 1] },
];

function XlRow({ r, n }: { r: XRow; n: number }) {
  // The empty cells to the right: C and D (debit, credit) are the ones dropped on a phone.
  const pad = (from: number) => [2, 3, 4].filter((c) => c >= from).map((c) => <td key={c} className={c < 4 ? 'c-dc' : undefined} />);
  const gut = r.tag === 'empty' ? <td className="p2r-gut" /> : r.tag ? <td className="p2r-gut" rowSpan={r.tag[1]}><span className="p2r-tag">{r.tag[0]}</span></td> : null;
  const c = r.cells ?? [];
  return (
    <tr style={{ '--i': r.i } as CSSProperties} className={r.kind === 'head' ? 'xl-head' : undefined}>
      {gut}
      <th>{n}</th>
      {r.kind === 'pic' && <td colSpan={2} rowSpan={2} className="p2r-pic"><span className="p2r-logo">HS</span></td>}
      {(r.kind === 'pic' || r.kind === 'pic2') && pad(2)}
      {r.kind === 'blank' && <><td /><td />{pad(2)}</>}
      {r.kind === 'text' && (c.length === 1 ? <><td colSpan={2} className="p2r-wrap">{c[0]}</td>{pad(2)}</> : <><td>{c[0]}</td><td className="p2r-wrap">{c[1]}</td>{pad(2)}</>)}
      {(r.kind === 'head' || r.kind === 'txn') && (
        <>
          <td>{c[0]}</td>
          <td lang={r.lang} className="p2r-wrap">{c[1].split('/').map((part, k, all) => (k < all.length - 1 ? <span key={k}>{part}/<wbr /></span> : part))}</td>
          <td className="num c-dc">{c[2]}</td><td className="num c-dc">{c[3]}</td><td className="num">{c[4]}</td>
        </>
      )}
    </tr>
  );
}

export function PageToRows() {
  const zone = (i: number) => ({ '--i': i } as CSSProperties);
  const chip = (i: number) => <span className="p2r-chip">{i + 1} {ZONES[i]}</span>;
  return (
    <figure className="p2r">
      <p className="p2r-label"><span className="sample-tag">{SAMPLE_LABEL}</span></p>
      <div className="p2r-panes">
        <div className="p2r-page" role="img" aria-label={`A sample bank statement page from an invented bank, in four marked parts: the bank's logo, the account details above the table, the transactions, and a line of text after them. ${SAMPLE_LABEL}.`}>
          <div aria-hidden="true">
            <div className="p2r-zone is-pic" style={zone(0)}>{chip(0)}<span className="p2r-logo">HS</span></div>
            <div className="p2r-zone" style={zone(1)}>
              {chip(1)}
              <p className="p2r-title">{BANK}</p>
              <dl className="p2r-cust">
                {DETAILS.map(([l, v]) => <div key={l}><dt>{l}</dt><dd>{v}</dd></div>)}
              </dl>
            </div>
            <div className="p2r-zone" style={zone(2)}>
              {chip(2)}
              <div className="p2r-cols"><span>Txn date</span><span>Description</span><span>Debit</span><span>Credit</span><span>Balance</span></div>
              {TXNS.map((t) => (
                <div key={t.date} className="p2r-txn">
                  <span>{t.date}</span>
                  <span lang={t.lang}>{t.lines.map((l) => <span key={l} className="p2r-line">{l}</span>)}</span>
                  <span>{t.dr}</span><span>{t.cr}</span><span>{t.bal}</span>
                </div>
              ))}
            </div>
            <div className="p2r-zone" style={zone(3)}>{chip(3)}<p className="p2r-foot">{FOOTER}</p></div>
          </div>
        </div>
        <svg className="p2r-arrow" viewBox="0 0 40 24" aria-hidden="true"><path d="M2 12h34M26 3l10 9-10 9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
        <div className="p2r-sheet card" role="img" aria-label={`The same page as a sheet in the Excel file, in order: the logo picture, an empty row, the details above the table, an empty row, the table rows, an empty row, then the text after the table. ${SAMPLE_LABEL}.`}>
          <div className="xl-bar" aria-hidden="true"><Icon name="file" /><span className="grow">april-statement.xlsx</span></div>
          <table aria-hidden="true">
            <thead><tr><th className="p2r-gut" /><th /><th>A</th><th>B</th><th className="c-dc">C</th><th className="c-dc">D</th><th>E</th></tr></thead>
            <tbody>{XROWS.map((r, k) => <XlRow key={k} r={r} n={k + 1} />)}</tbody>
          </table>
        </div>
      </div>
      <figcaption>
        <p>The Excel file follows the page: the picture first, the details above the table, the table, then the text after it, with an empty row between the parts.</p>
        <p>The editor shows the same details above and below the grid. Pictures are in the Excel file only, and full-page scans are not copied into it. Details are read from the page like the rows are, so look them over before you export.</p>
      </figcaption>
    </figure>
  );
}
