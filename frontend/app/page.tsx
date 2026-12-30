import type { Metadata } from 'next';
import Link from 'next/link';
import ContactForm from '@/components/ContactForm';
import FileJourney from '@/components/FileJourney';
import Icon from '@/components/Icon';
import JsonLd from '@/components/JsonLd';
import LandingDemo from '@/components/LandingDemo';
import { HowItRuns, PageToRows } from '@/components/LandingFlow';
import Mark from '@/components/Mark';
import Reveal from '@/components/Reveal';
import { organizationLd, softwareApplicationLd } from '@/lib/jsonld';
import { OG_IMAGE, absUrl } from '@/lib/site';

const description =
  'LipiParse reads Gujarati, Hindi and English documents into rows, shows them beside the original so you can compare, and lets you fix any cell before you export to Excel, CSV or Markdown.';

export const metadata: Metadata = {
  description,
  alternates: { canonical: absUrl('/') },
  openGraph: { type: 'website', title: 'LipiParse: Excel from PDFs and scans, beside the original', description, url: absUrl('/'), siteName: 'LipiParse', images: [OG_IMAGE] },
};

const TYPES = [
  { name: 'Bank statements', text: 'Date, narration, debit, credit and balance, one row per transaction. Gujarati and Hindi narrations stay in their own script.', status: 'First release', href: '/bank-statements/' },
  { name: 'Invoices', text: 'Vendor, invoice number, date, line items and tax.', status: 'Planned', href: '/invoices/' },
  { name: 'Investment statements', text: 'Holdings, quantity, price and value.', status: 'Planned' },
];

const PRINCIPLES = [
  ['The original beside the data', 'You never have to trust a number you cannot see. The page it came from is right there, view only.'],
  ['Fix any cell', 'Type over a value that was read wrong. A changed cell stays tinted until you save, so you can see what you touched.'],
  ['Your edits are yours', 'Every save is a new revision, labelled edited by you. Revision 1, the original reading, is never overwritten.'],
];

export default function Landing() {
  return (
    <div className="landing">
      <JsonLd data={softwareApplicationLd(description)} />
      <JsonLd data={organizationLd()} />
      <div className="wrap">
        <section className="hero" aria-labelledby="hero-h">
          <div className="hero-copy">
            <h1 id="hero-h">PDFs and scans in. <em>Reviewed</em> Excel out.</h1>
            <p className="lead">
              LipiParse reads Gujarati, Hindi and English documents into rows, puts them beside the original so you can compare, and lets you fix any cell before you export.
            </p>
            <div className="cta-row">
              <Link className="btn btn-primary btn-lg" href="/workspace/"><Icon name="upload" />Upload a file</Link>
            </div>
            <p className="hero-note">Sign in with Google to start</p>
          </div>
          <LandingDemo />
        </section>

        <section className="band" aria-labelledby="how">
          <div className="band-head">
            <h2 id="how">How a job runs</h2>
            <p>Four steps, and nothing is exported until you have seen it.</p>
          </div>
          <HowItRuns />
        </section>

        <section className="band" aria-labelledby="read">
          <div className="band-head">
            <h2 id="read">The whole page, not just the rows</h2>
            <p>Beyond the transaction rows, LipiParse keeps the details printed above and below the table and pictures such as a bank logo. The Excel file puts them in page order: picture, details, table, then the text after it.</p>
          </div>
          <PageToRows />
        </section>

        <section className="band" aria-labelledby="types">
          <div className="band-head">
            <h2 id="types">Document types</h2>
            <p>Digital PDFs, scanned PDFs, phone photos (JPG, PNG, TIFF) and Word files (.docx). A Word file&rsquo;s text and tables are read directly; pictures inside it are not read.</p>
          </div>
          <ul className="type-list">
            {TYPES.map((t) => (
              <li key={t.name}>
                <h3>{t.name}</h3>
                <p><span className={t.status === 'Planned' ? 'badge badge-outline' : 'badge'}>{t.status}</span></p>
                <p>{t.text}</p>
                <p>{t.href && <Link className="link" href={t.href}>{t.name}, in detail</Link>}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="band" aria-labelledby="checked">
          <div className="band-head">
            <h2 id="checked">Seen, not trusted blind</h2>
            <p>Most converters hand you a spreadsheet and ask you to trust it. LipiParse puts the page next to the rows, so you decide.</p>
          </div>
          <div className="types">
            {PRINCIPLES.map(([t, p]) => <div key={t} className="card"><h3>{t}</h3><p>{p}</p></div>)}
          </div>
        </section>

        <section className="band" aria-labelledby="scripts">
          <div className="band-head">
            <h2 id="scripts">Your script, read as written</h2>
            <p>Gujarati, Hindi and English documents are supported today, and Gujarati and Hindi narrations stay in their own script in the grid and in the Excel file. Need another language? We can add support for it: <Link className="link" href="/#contact">contact us</Link>.</p>
          </div>
          <div className="scripts" aria-label="Same word in three scripts">
            <div className="card">
              <div><p className="word" lang="gu">ભાડું</p><p className="cap">Gujarati</p></div>
              <div><p className="word" lang="hi">किराया</p><p className="cap">Hindi</p></div>
              <div><p className="word" lang="en">Rent</p><p className="cap">English</p></div>
            </div>
          </div>
        </section>

        <section className="band" aria-labelledby="live">
          <div className="band-head">
            <h2 id="live">Where your files live</h2>
            <p>Your file, and everything read from it, is stored encrypted on our server. Files are kept for 30 days, then deleted. <Link className="link" href="/privacy/">Read the privacy notes</Link> and the <Link className="link" href="/terms/">terms</Link>.</p>
          </div>
          <FileJourney />
          <div className="facts">
            <div className="card"><p className="big">7-day grace</p><p>Switch history off and your files are deleted after 7 days.</p></div>
            <div className="card"><p className="big">Saving to Google Drive <span className="badge badge-outline">Planned</span></p><p>Saving results to your own Google Drive is planned and is not available yet.</p></div>
          </div>
        </section>

        <section className="band firms" id="contact" aria-labelledby="firms-h">
          <div>
            <div className="band-head">
              <h2 id="firms-h">For accounting firms and bookkeepers</h2>
              <p>Month-end work for many clients, in Gujarati, Hindi or English. Tell us about your firm and we will reply by email.</p>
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
