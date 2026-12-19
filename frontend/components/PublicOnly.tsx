'use client';

import { usePathname } from 'next/navigation';
import type { ReactNode } from 'react';

/** Public-site chrome (nav, sign in, footer) is hidden inside the workspace, which has its own sidebar. */
export default function PublicOnly({ children }: { children: ReactNode }) {
  return (usePathname() ?? '').startsWith('/workspace') ? null : <>{children}</>;
}
