import type { Metadata } from 'next';
import type { ReactNode } from 'react';

// The page itself is a client component, so its metadata lives here. Sign-in is not something to find in a search.
export const metadata: Metadata = {
  title: 'Sign in',
  description: 'Sign in to LipiParse with your Google account.',
  robots: { index: false, follow: false },
};

export default function LoginLayout({ children }: { children: ReactNode }) {
  return children;
}
