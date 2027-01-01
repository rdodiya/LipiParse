import type { Metadata } from 'next';
import { Inter, Noto_Sans_Devanagari, Noto_Sans_Gujarati } from 'next/font/google';
import Link from 'next/link';
import BuiltBy from '@/components/BuiltBy';
import PublicOnly from '@/components/PublicOnly';
import SiteHeader from '@/components/SiteHeader';
import { API_ORIGIN, buildCsp } from '@/lib/csp';
import { BASE_PATH, OG_IMAGE, PUBLIC_NAV } from '@/lib/site';
import Providers from './providers';
import './globals.css';

// Pages set their own title and description; the title becomes "Privacy | LipiParse" and so on.
// Icons are in public/, so the base path is added here by hand (Next adds it to links, not to these strings).
// A page that sets its own openGraph replaces this one whole, so it must repeat `images: [OG_IMAGE]`.
export const metadata: Metadata = {
  title: { default: 'LipiParse: Excel from PDFs and scans, beside the original', template: '%s | LipiParse' },
  description:
    'Upload a PDF, scan, photo or Word file, see the original beside the extracted data, fix what OCR got wrong, then export to Excel, CSV or Markdown.',
  icons: {
    icon: [
      { url: `${BASE_PATH}/icon.svg`, type: 'image/svg+xml' },
      { url: `${BASE_PATH}/icon-32.png`, type: 'image/png', sizes: '32x32' },
    ],
    apple: `${BASE_PATH}/apple-touch-icon.png`,
  },
  openGraph: { type: 'website', siteName: 'LipiParse', images: [OG_IMAGE] },
  twitter: { card: 'summary_large_image', images: [OG_IMAGE] },
};

const FOOT_LINKS = [
  { href: '/how-to/bank-statement-to-excel/', label: 'How to convert a bank statement' },
  { href: '/convert/pdf-to-excel/', label: 'Convert PDF to Excel' },
  { href: '/privacy/', label: 'Privacy' },
  { href: '/terms/', label: 'Terms' },
];

// Light or dark before first paint: the saved choice, else the system's.
const prePaint = `(function () {
  var p = new URLSearchParams(location.search), m = null;
  try { m = localStorage.getItem('lp-mode'); } catch (e) {}
  m = p.get('mode') || m || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.dataset.mode = m === 'dark' ? 'dark' : 'light';
})();`;

// Inter for Latin, Noto Sans for Gujarati and Devanagari. next/font downloads the files at build time and serves them
// from the site itself, so a visitor's browser never contacts Google. globals.css reads the three variables.
const inter = Inter({ subsets: ['latin', 'latin-ext'], weight: 'variable', display: 'swap', variable: '--font-inter' });
const gujarati = Noto_Sans_Gujarati({ subsets: ['gujarati', 'latin'], weight: ['400', '500', '600'], display: 'swap', variable: '--font-gujarati' });
const devanagari = Noto_Sans_Devanagari({ subsets: ['devanagari', 'latin'], weight: ['400', '500', '600'], display: 'swap', variable: '--font-devanagari' });

const csp = buildCsp({ apiOrigin: API_ORIGIN, dev: process.env.NODE_ENV !== 'production' });

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the pre-paint script adds data-mode before React hydrates.
    <html lang="en" className={`${inter.variable} ${gujarati.variable} ${devanagari.variable}`} suppressHydrationWarning>
      <head>
        {/* CSP as a meta tag: Pages cannot set headers. 'unsafe-inline' for scripts is a known limit, see lib/csp.ts. */}
        <meta httpEquiv="Content-Security-Policy" content={csp} />
        <script dangerouslySetInnerHTML={{ __html: prePaint }} />
      </head>
      <body>
        <Providers>
          <a className="skip" href="#main">Skip to content</a>
          <SiteHeader />
          <main id="main" tabIndex={-1}>{children}</main>
          {/* One footer for every page; the site links are for public pages only (the workspace has its own sidebar). */}
          <footer className="foot">
            <div className="wrap">
              <PublicOnly>
                <nav aria-label="More">
                  {[...PUBLIC_NAV, ...FOOT_LINKS].map((l) => (
                    <Link key={l.href} href={l.href}>{l.label}</Link>
                  ))}
                </nav>
                <p>Your files and their data are stored encrypted, and kept for 30 days.</p>
              </PublicOnly>
              <BuiltBy />
            </div>
          </footer>
        </Providers>
        <script
          type="module"
          src="https://static.cloudflareinsights.com/beacon.min.js"
          data-cf-beacon='{"token": "2a30b31f8fb247779d195529ba471096"}'
        />
      </body>
    </html>
  );
}
