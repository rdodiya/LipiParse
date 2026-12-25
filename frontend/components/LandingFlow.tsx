import type { CSSProperties, ReactNode } from 'react';
import Icon, { type IconName } from '@/components/Icon';
import Mark from '@/components/Mark';
import { BASE_PATH } from '@/lib/site';

// The landing's "How a job runs" walk-through and the "From the page to rows" figure (DESIGN.md Motion 11 and 12).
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

type Step = { title: string; icon: IconName; text: string; proof: string; fig: ReactNode };

const STEPS: Step[] = [
  {
    title: 'Upload',
    icon: 'upload',
    text: 'Drop in a PDF, a scan or a phone photo. A locked PDF asks for its password once, and the password is never stored.',
    proof: 'PDF, JPG, PNG and TIFF',
    fig: <Shot name="upload" w={796} h={420} className="shot-sm" alt="The upload box: drop a PDF or image file here, or choose a file." />,
  },
  {
    title: 'Preview',
    icon: 'eye',
    text: 'Your original sits on the left, the extracted rows on the right, so you can read one against the other. Select a row to find its line.',
    proof: 'The original and the rows, side by side',
    fig: <Shot name="review" w={1280} h={653} mobile={{ w: 884, h: 668 }} alt="The job page: the original statement on the left and the extracted rows on the right, with row 7 selected." />,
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
    text: 'Excel, CSV or Markdown, from the latest saved revision. Gujarati and Hindi narrations stay in their own script in the file.',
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

// "From the page to rows": an invented bank, account holder and transactions, laid out like a typical bank statement.
// Descriptions wrap over two or three lines on the page and land as one row each in the table.
// The customer block is drawn on the page only: reading it is not built, so it is never outlined or shown in the table.
// Amounts stay under 100,000 so they group the same way in every locale.
type Txn = { date: string; lines: string[]; lang?: string; dr: string; cr: string; bal: string };
const TXNS: Txn[] = [
  { date: '02-04-26', lines: ['CARD 4821/', 'Northwind Grocers/', 'groceries'], dr: '1,250.00', cr: '', bal: '48,750.00' },
  { date: '04-04-26', lines: ['TRANSFER CR-Oakwood', 'Traders-Invoice 2231', 'April supply'], dr: '', cr: '6,000.00', bal: '54,750.00' },
  { date: '07-04-26', lines: ['ATM WDL/Sample branch', 'ATM/Riverside'], dr: '500.00', cr: '', bal: '54,250.00' },
  { date: '10-04-26', lines: ['ભાડું દુકાન નં. 4/', 'Rent April'], lang: 'gu', dr: '1,800.00', cr: '', bal: '52,450.00' },
  { date: '15-04-26', lines: ['TRANSFER/ग्राहक भुगतान/', 'Order 7781'], lang: 'hi', dr: '', cr: '2,730.00', bal: '55,180.00' },
];

export function PageToRows() {
  return (
    <figure className="p2r">
      <p className="p2r-label"><span className="sample-tag">{SAMPLE_LABEL}</span></p>
      <div className="p2r-panes">
        <div className="p2r-page" role="img" aria-label={`A sample bank statement page from an invented bank. Each transaction, including descriptions that run over two or three lines, is outlined and numbered. ${SAMPLE_LABEL}.`}>
          <div aria-hidden="true">
            <div className="p2r-bank">
              <span className="p2r-logo">HS</span>
              <div><p className="p2r-title">Harbor Sample Bank</p><p className="p2r-meta">Sample branch, Riverside</p></div>
              <p className="p2r-doc">Statement of account</p>
            </div>
            <dl className="p2r-cust">
              <div><dt>Account holder</dt><dd>Alex J. Morgan</dd></div>
              <div><dt>Account no.</dt><dd>XXXXXX7342</dd></div>
              <div><dt>Address</dt><dd>12 Sample Street, Riverside</dd></div>
              <div><dt>Period</dt><dd>01-04-26 to 30-04-26</dd></div>
            </dl>
            <div className="p2r-cols"><span>Txn date</span><span>Description</span><span>Debit</span><span>Credit</span><span>Balance</span></div>
            <div className="p2r-open"><span /><span>Opening balance</span><span /><span /><span>50,000.00</span></div>
            {TXNS.map((t, i) => (
              <div key={t.date} className="p2r-txn" style={{ '--i': i } as CSSProperties}>
                <span className="p2r-tag">{i + 1}</span>
                <span>{t.date}</span>
                <span lang={t.lang}>{t.lines.map((l) => <span key={l} className="p2r-line">{l}</span>)}</span>
                <span>{t.dr}</span><span>{t.cr}</span><span>{t.bal}</span>
              </div>
            ))}
          </div>
        </div>
        <svg className="p2r-arrow" viewBox="0 0 40 24" aria-hidden="true"><path d="M2 12h34M26 3l10 9-10 9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
        <div className="p2r-sheet card">
          <table className="grid" aria-label={`The same transactions as rows: date, description, debit, credit, balance. ${SAMPLE_LABEL}.`}>
            <thead><tr><th className="c-n">#</th><th>Date</th><th>Description</th><th className="num">Debit</th><th className="num">Credit</th><th className="num">Balance</th></tr></thead>
            <tbody>
              {TXNS.map((t, i) => (
                <tr key={t.date} style={{ '--i': i } as CSSProperties}>
                  <td className="c-n"><span className="p2r-tag">{i + 1}</span></td>
                  <td>{t.date}</td>
                  <td lang={t.lang} className="p2r-desc">{t.lines.join(' ').replace(/\/ /g, '/')}</td>
                  <td className="num">{t.dr}</td>
                  <td className="num">{t.cr}</td>
                  <td className="num">{t.bal}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <figcaption>Each numbered transaction on the page lands as one row, its wrapped description joined into one cell. The account details at the top stay on the page.</figcaption>
    </figure>
  );
}
