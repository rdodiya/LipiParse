import type { Metadata } from 'next';
import Link from 'next/link';
import ContactForm from '@/components/ContactForm';
import Icon from '@/components/Icon';
import LandingDemo from '@/components/LandingDemo';
import Mark from '@/components/Mark';
import Reveal from '@/components/Reveal';
import { absUrl } from '@/lib/site';

const description =
  'LipiParse reads Gujarati, Hindi and English documents, checks every row against its own totals, and lets you fix mistakes before you export to Excel, CSV or Markdown.';

export const metadata: Metadata = {
  description,
  alternates: { canonical: absUrl('/') },
  openGraph: { type: 'website', title: 'LipiParse: checked Excel from PDFs and scans', description, url: absUrl('/'), siteName: 'LipiParse' },
};

const STEPS = [
  ['Upload', 'A PDF, scan or phone photo. Locked PDFs ask for the password once and never store it.'],
  ['Preview', 'Your original sits on the left, the extracted rows on the right. Select a row to find its line.'],
  ['Edit and search', 'Fix any cell. The original is never overwritten: your changes are saved as a new revision.'],
  ['Export', 'Excel, CSV or Markdown, from the latest revision.'],
];

const TYPES = [
  { name: 'Bank statements', check: 'Each balance equals the previous balance, minus debits, plus credits. The row that does not agree is named and its cell ringed.', status: 'First release', href: '/bank-statements/' },
  { name: 'GST invoices', check: 'GSTIN format and check digit. Totals equal line items plus tax.', status: 'Planned', href: '/invoices/' },
  { name: 'Investment statements', check: 'Quantity times price equals value. Totals add up.', status: 'Planned' },
];

const PRINCIPLES = [
  ['The original beside the data', 'You never have to trust a number you cannot see. The page it came from is right there, view only.'],
  ['Failures are specific', 'Not a vague error: which row, which check, and the numbers behind it. Fix the cell and the check clears.'],
  ['Your edits are yours', 'Every save is a new revision, labelled edited by you. Revision 1, the original reading, is never overwritten.'],
];

export default function Landing() {
  return (
    <div className="landing">
      <div className="wrap">
        <section className="hero" aria-labelledby="hero-h">
          <div className="hero-copy">
            <h1 id="hero-h">PDFs and scans in. <em>Checked</em> Excel out.</h1>
            <p className="lead">
              LipiParse reads Gujarati, Hindi and English documents, checks every row against its own totals, and lets you fix mistakes before you export.
            </p>
            <div className="cta-row">
              <Link className="btn btn-primary btn-lg" href="/workspace/"><Icon name="upload" />Upload a file</Link>
              <Link className="btn btn-lg" href="/login/">See a sample</Link>
            </div>
            <p className="hero-note">Sign in with Google to start.</p>
            <ul className="legend" aria-label="Check marks">
              <li><Mark kind="ok" />Agrees with the original</li>
              <li><Mark kind="fail" />Differs, needs review</li>
            </ul>
          </div>
          <LandingDemo />
        </section>

        <section className="band" aria-labelledby="how">
          <div className="band-head">
            <h2 id="how">How a job runs</h2>
            <p>Four steps, and nothing is exported until you have seen it.</p>
          </div>
          <ol className="steps">
            {STEPS.map(([t, p]) => <li key={t} className="card"><h3>{t}</h3><p>{p}</p></li>)}
          </ol>
        </section>

        <section className="band" aria-labelledby="types">
          <div className="band-head">
            <h2 id="types">Document types and their checks</h2>
            <p>Digital PDFs, scanned PDFs and phone photos (JPG, PNG, TIFF). Each document type brings its own check.</p>
          </div>
          <div className="types">
            {TYPES.map((t) => (
              <div key={t.name} className="card">
                <p><span className={t.status === 'Planned' ? 'badge badge-outline' : 'badge'}>{t.status}</span></p>
                <h3>{t.name}</h3>
                <p>{t.check}</p>
                {t.href && <p><Link className="link" href={t.href}>{t.name}, in detail</Link></p>}
              </div>
            ))}
          </div>
        </section>

        <section className="band" aria-labelledby="checked">
          <div className="band-head">
            <h2 id="checked">Checked, not guessed</h2>
            <p>Most converters hand you a spreadsheet and ask you to trust it. LipiParse shows its working.</p>
          </div>
          <div className="types">
            {PRINCIPLES.map(([t, p]) => <div key={t} className="card"><h3>{t}</h3><p>{p}</p></div>)}
          </div>
        </section>

        <section className="band" aria-labelledby="scripts">
          <div className="band-head">
            <h2 id="scripts">Your script, read as written</h2>
            <p>Gujarati and Hindi narrations stay in their own script in the grid and in the Excel file.</p>
          </div>
          <div className="scripts" aria-label="Same word in three scripts">
            <div className="card"><p className="word" lang="gu">ભાડું</p><p className="cap">Gujarati</p></div>
            <div className="card"><p className="word" lang="hi">किराया</p><p className="cap">Hindi</p></div>
            <div className="card"><p className="word" lang="en">Rent</p><p className="cap">English</p></div>
          </div>
        </section>

        <section className="band" aria-labelledby="live">
          <div className="band-head">
            <h2 id="live">Where your files live</h2>
            <p>Files are kept for 30 days on our server, then deleted. Uploaded files are encrypted at rest. Extracted text, file names and search data are not yet encrypted. <Link className="link" href="/privacy/">Read the privacy notes</Link></p>
          </div>
          <div className="facts">
            <div className="card"><p className="big">30 days</p><p>Files and results are kept on our server, then deleted.</p></div>
            <div className="card"><p className="big">Files encrypted</p><p>Extracted data is not yet. Google Drive tokens are.</p></div>
            <div className="card"><p className="big">7-day grace</p><p>Switch history off and your files are deleted after 7 days.</p></div>
            <div className="card"><p className="big mono">LipiParse/</p><p>Or save results to this folder in your own Google Drive.</p></div>
          </div>
        </section>

        <section className="band firms" id="contact" aria-labelledby="firms-h">
          <div>
            <div className="band-head">
              <h2 id="firms-h">For CA firms and bookkeepers</h2>
              <p>Month-end work for many clients, many of them in Gujarati or Hindi. Tell us about your firm and we will reply by email.</p>
            </div>
            <ul className="firm-list">
              <li><Mark kind="ok" /><span><strong>Parties.</strong> Each client is a party, so their jobs and history stay apart.</span></li>
              <li><Mark kind="ok" /><span><strong>Search across documents.</strong> Find a word inside any job from the last 30 days, in any script.</span></li>
              <li><Icon name="templates" className="mk" /><span><strong>Saved templates</strong> for a client&rsquo;s recurring layout.<span className="badge badge-outline">Planned</span></span></li>
              <li><Icon name="compare" className="mk" /><span><strong>Ledger compare</strong> against the other party&rsquo;s books.<span className="badge badge-outline">Planned</span></span></li>
              <li><Icon name="building" className="mk" /><span><strong>A firm workspace</strong> with its own parties and history.<span className="badge badge-outline">Planned</span></span></li>
            </ul>
          </div>
          <ContactForm />
        </section>

        <section className="band closing" aria-labelledby="try">
          <h2 id="try">Try it on one statement</h2>
          <div><Link className="btn btn-primary btn-lg" href="/workspace/"><Icon name="upload" />Upload a file</Link></div>
        </section>
      </div>
      <Reveal />
    </div>
  );
}
