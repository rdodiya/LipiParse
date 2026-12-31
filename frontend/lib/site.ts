// Where the built site lives, for canonical URLs, Open Graph and the sitemap.
// Both are read at build time. The origin defaults to this repository's GitHub Pages origin;
// set NEXT_PUBLIC_SITE_ORIGIN (no trailing slash) for a custom domain, and leave NEXT_PUBLIC_BASE_PATH empty there.
export const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? '';
export const SITE_ORIGIN = process.env.NEXT_PUBLIC_SITE_ORIGIN ?? 'https://rdodiya.github.io';

/** Absolute URL of a site path such as "/privacy/" (the base path is added here, next/link adds it for in-app links). */
export const absUrl = (path: string) => `${SITE_ORIGIN}${BASE_PATH}${path}`;

/** The social preview (public/og.png, 1200x630). Absolute, because link previews need a full URL. */
export const OG_IMAGE = { url: absUrl('/og.png'), width: 1200, height: 630, alt: 'LipiParse: PDFs and scans in, reviewed Excel out' };

/** The footer's "Built by" links (components/BuiltBy.tsx). Paste the LinkedIn profile address here; while it is empty the LinkedIn link is not shown. */
export const LINKEDIN_URL = 'https://www.linkedin.com/in/rdodiya/';
export const AUTHOR_EMAIL = 'rdodiya2601@gmail.com';

/** The public links in the header and footer (DESIGN.md Navigation). Contact is the firms enquiry form on the landing page. */
export const PUBLIC_NAV = [
  { href: '/bank-statements/', label: 'Bank statements' },
  { href: '/invoices/', label: 'Invoices' },
  { href: '/audit-ledger/', label: 'Audit ledger' },
  { href: '/pricing/', label: 'Pricing' },
  { href: '/#contact', label: 'Contact' },
] as const;
