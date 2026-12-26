import type { Metadata } from 'next';
import Link from 'next/link';

// Next adds noindex to a not-found page itself.
export const metadata: Metadata = {
  title: 'Page not found',
  description: 'That address does not exist on LipiParse.',
};

export default function NotFound() {
  return (
    <div className="wrap state-page">
      <div className="inner">
        <p className="code">404</p>
        <h2>Page not found</h2>
        <p>That address does not exist. Go back to the start page.</p>
        <Link className="btn" href="/">
          Back to LipiParse
        </Link>
      </div>
    </div>
  );
}
