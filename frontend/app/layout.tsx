import type { Metadata } from 'next';
import Link from 'next/link';
import PublicOnly from '@/components/PublicOnly';
import SiteHeader from '@/components/SiteHeader';
import { API_ORIGIN, buildCsp } from '@/lib/csp';
import { PUBLIC_NAV } from '@/lib/site';
import Providers from './providers';
import './globals.css';

// Pages set their own title and description; the title becomes "Privacy | LipiParse" and so on.
export const metadata: Metadata = {
  title: { default: 'LipiParse: Excel from PDFs and scans, beside the original', template: '%s | LipiParse' },
  description:
    'Upload a PDF or scan, see the original beside the extracted data, fix what OCR got wrong, then export to Excel, CSV or Markdown.',
  openGraph: { type: 'website', siteName: 'LipiParse' },
};

const FOOT_LINKS = [
  { href: '/how-to/bank-statement-to-excel/', label: 'How to convert a bank statement' },
  { href: '/convert/pdf-to-excel/', label: 'Convert PDF to Excel' },
  { href: '/privacy/', label: 'Privacy' },
];

// Light or dark before first paint: the saved choice, else the system's.
const prePaint = `(function () {
  var p = new URLSearchParams(location.search), m = null;
  try { m = localStorage.getItem('lp-mode'); } catch (e) {}
  m = p.get('mode') || m || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.dataset.mode = m === 'dark' ? 'dark' : 'light';
})();`;

// Inter for Latin, Noto Sans for Gujarati and Devanagari. A <link> (not next/font/google)
// so the build never needs the network; the CSS stack falls back to system-ui offline.
const fonts =
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;650&family=Noto+Sans+Gujarati:wght@400;500;600&family=Noto+Sans+Devanagari:wght@400;500;600&display=swap';

const csp = buildCsp({ apiOrigin: API_ORIGIN, dev: process.env.NODE_ENV !== 'production' });

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the pre-paint script adds data-mode before React hydrates.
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
        <Providers>
          <a className="skip" href="#main">Skip to content</a>
          <SiteHeader />
          <main id="main" tabIndex={-1}>{children}</main>
          <PublicOnly>
            <footer className="foot">
              <div className="wrap">
                <nav aria-label="More">
                  {[...PUBLIC_NAV, ...FOOT_LINKS].map((l) => (
                    <Link key={l.href} href={l.href}>{l.label}</Link>
                  ))}
                </nav>
                <p>Your files and their data are stored encrypted, and kept for 30 days.</p>
                <p className="foot-made">Made with love by Indian Raj</p>
              </div>
            </footer>
          </PublicOnly>
        </Providers>
      </body>
    </html>
  );
}
