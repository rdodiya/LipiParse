import type { Metadata } from 'next';
import Link from 'next/link';
import { ModeSwitch, ThemeSwitch } from '@/components/HeaderControls';
import Providers from './providers';
import './globals.css';

export const metadata: Metadata = {
  title: 'LipiParse: checked Excel from PDFs and scans',
  description:
    'Upload a PDF or scan, see the original beside the extracted data, fix what OCR got wrong, then export to Excel, CSV or Markdown.',
};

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

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the pre-paint script adds data-theme / data-mode before React hydrates.
    <html lang="en" suppressHydrationWarning>
      <head>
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
          <div className="top-right">
            <ThemeSwitch />
            <ModeSwitch />
          </div>
        </header>
        <main id="main">
          <Providers>{children}</Providers>
        </main>
      </body>
    </html>
  );
}
