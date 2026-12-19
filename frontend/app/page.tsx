import type { Metadata } from 'next';
import Link from 'next/link';
import Mark from '@/components/Mark';
import LandingDemo from '@/components/LandingDemo';
import { absUrl } from '@/lib/site';

const description =
  'LipiParse reads Gujarati, Hindi and English documents, checks every row against its own totals, and lets you fix mistakes before you export to Excel, CSV or Markdown.';

export const metadata: Metadata = {
  description,
  alternates: { canonical: absUrl('/') },
  openGraph: { type: 'website', title: 'LipiParse: checked Excel from PDFs and scans', description, url: absUrl('/'), siteName: 'LipiParse' },
};

const UploadIcon = () => (
  <svg className="i" viewBox="0 0 16 16" aria-hidden="true">
    <path d="M8 11V2.5M4.5 6L8 2.5 11.5 6M2.5 13.5h11" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

export default function Landing() {
  return (
    <>
      <div className="home-hero wall">
        <div className="hero-copy pane">
          <h1>PDFs and scans in. Checked Excel out.</h1>
          <p className="lead">
            LipiParse reads Gujarati, Hindi and English documents, checks every row against its own totals, and lets you fix mistakes before you export.
          </p>
          <div className="cta-row">
            <Link className="btn btn-primary btn-lg" href="/workspace/">
              <UploadIcon />
              Upload a file
            </Link>
            <Link className="btn btn-quiet btn-lg" href="/login/">
              See a sample
            </Link>
          </div>
          <p className="muted small">Free trial: 2 scans, up to 3 pages each. Sign in with Google.</p>
          <ul className="legend" aria-label="Check marks">
            <li><Mark kind="ok" />Agrees with the original</li>
            <li><Mark kind="fail" />Differs, needs review</li>
          </ul>
        </div>
        <LandingDemo />
      </div>

      <section className="band two" aria-labelledby="how">
        <h2 id="how">How a job runs</h2>
        <ol className="steps">
          <li><strong>Upload.</strong> A PDF, scan or phone photo. Locked PDFs ask for the password once and never store it.</li>
          <li><strong>Preview.</strong> Your original sits on the left, the extracted rows on the right.</li>
          <li><strong>Edit and search.</strong> Fix any cell. The original is never overwritten: your changes are saved as a new revision.</li>
          <li><strong>Export.</strong> Excel, CSV or Markdown, from the latest revision.</li>
        </ol>
      </section>

      <section className="band two" aria-labelledby="checked">
        <h2 id="checked">What gets checked</h2>
        <table className="plain" aria-label="Checks by document type">
          <thead>
            <tr><th>Document</th><th>Check</th><th>Status</th></tr>
          </thead>
          <tbody>
            <tr><td>Bank statement</td><td>Each balance equals the previous balance plus credits minus debits</td><td>First release</td></tr>
            <tr><td>GST invoice</td><td>GSTIN format and check digit. Totals equal line items plus tax</td><td>Planned</td></tr>
            <tr><td>Investment statement</td><td>Quantity times price equals value. Totals add up</td><td>Planned</td></tr>
          </tbody>
        </table>
      </section>

      <section className="band scripts-band" aria-labelledby="scripts">
        <h2 id="scripts">Your script, read as written</h2>
        <div className="script-row" aria-label="Same word in three scripts">
          <p lang="gu">ભાડું</p>
          <p lang="hi">किराया</p>
          <p lang="en">Rent</p>
        </div>
        <p className="muted">Gujarati and Hindi narrations stay in their own script in the grid and in the Excel file.</p>
      </section>

      <section className="band two" aria-labelledby="live">
        <h2 id="live">Where your files live</h2>
        <div className="prose">
          <p>
            Files are kept for 30 days on our server, then deleted. They are not encrypted at rest. Switch history off and they are deleted after a 7-day
            grace period, or save results to a <span className="mono">LipiParse/</span> folder in your own Google Drive.
          </p>
          <p><Link href="/privacy/">Read the privacy notes</Link></p>
        </div>
      </section>

      <section className="band closing" aria-labelledby="try">
        <h2 id="try">Try it on one statement</h2>
        <Link className="btn btn-primary btn-lg" href="/workspace/">
          <UploadIcon />
          Upload a file
        </Link>
      </section>
    </>
  );
}
