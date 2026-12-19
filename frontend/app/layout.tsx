import type { Metadata } from 'next';
import Link from 'next/link';
import { ModeSwitch, ThemeSwitch } from '@/components/HeaderControls';
import PublicOnly from '@/components/PublicOnly';
import { API_ORIGIN, buildCsp } from '@/lib/csp';
import { PUBLIC_NAV } from '@/lib/site';
import Providers from './providers';
import './globals.css';

// Pages set their own title and description; the title becomes "Privacy | LipiParse" and so on.
export const metadata: Metadata = {
  title: { default: 'LipiParse: checked Excel from PDFs and scans', template: '%s | LipiParse' },
  description:
    'Upload a PDF or scan, see the original beside the extracted data, fix what OCR got wrong, then export to Excel, CSV or Markdown.',
  openGraph: { type: 'website', siteName: 'LipiParse' },
};

const FOOT_LINKS = [
  { href: '/how-to/bank-statement-to-excel/', label: 'How to convert a bank statement' },
  { href: '/convert/pdf-to-excel/', label: 'Convert PDF to Excel' },
  { href: '/privacy/', label: 'Privacy' },
];

// Set theme and mode before first paint. Mode follows the system until the user picks one.
const prePaint = `(function () {
  var p = new URLSearchParams(location.search), s = {};
  try { s = { t: localStorage.getItem('lp-theme'), m: localStorage.getItem('lp-mode') }; } catch (e) {}
  var t = p.get('theme') || s.t || 'green';
  var m = p.get('mode') || s.m || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.dataset.theme = t; document.documentElement.dataset.mode = m;
})();`;

// Anek Latin, Gujarati and Devanagari share one family. A <link> (not next/font/google)
// so the build never needs the network; the CSS stack falls back to system-ui offline.
const fonts =
  'https://fonts.googleapis.com/css2?family=Anek+Latin:wght@400;500;600&family=Anek+Gujarati:wght@400;500;600&family=Anek+Devanagari:wght@400;500;600&display=swap';

const csp = buildCsp({ apiOrigin: API_ORIGIN, dev: process.env.NODE_ENV !== 'production' });

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the pre-paint script adds data-theme / data-mode before React hydrates.
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* CSP as a meta tag: Pages cannot set headers. 'unsafe-inline' for scripts is a known limit, see lib/csp.ts. */}
        <meta httpEquiv="Content-Security-Policy" content={csp} />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link rel="stylesheet" href={fonts} />
        <script dangerouslySetInnerHTML={{ __html: prePaint }} />
      </head>
      <body>
        <a className="skip" href="#main">Skip to content</a>
        <header className="top">
          <Link className="brand" href="/" aria-label="LipiParse home">
            <span className="brand-mark" aria-hidden="true" />
            <span>LipiParse</span>
          </Link>
          <PublicOnly>
            <nav className="pub-nav" aria-label="Product">
              {PUBLIC_NAV.map((l) => (
                <Link key={l.href} href={l.href}>{l.label}</Link>
              ))}
            </nav>
          </PublicOnly>
          <div className="top-right">
            <ThemeSwitch />
            <ModeSwitch />
            <PublicOnly>
              <Link className="link-quiet" href="/login/">Sign in</Link>
              <Link className="btn btn-primary" href="/workspace/">Upload a file</Link>
            </PublicOnly>
          </div>
        </header>
        <main id="main">
          <Providers>{children}</Providers>
        </main>
        <PublicOnly>
          <footer className="foot">
            <nav aria-label="More">
              {[...PUBLIC_NAV, ...FOOT_LINKS].map((l) => (
                <Link key={l.href} href={l.href}>{l.label}</Link>
              ))}
            </nav>
          </footer>
        </PublicOnly>
      </body>
    </html>
  );
}
