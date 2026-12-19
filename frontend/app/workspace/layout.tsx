'use client';

import { usePathname, useRouter } from 'next/navigation';
import { useEffect, type ReactNode } from 'react';
import { useAuth } from '@/lib/auth';
import { RequireConfig } from '@/lib/configContext';

/** Client-side guard (static export has no middleware). Sends signed-out users to login and back to the same page. */
export default function WorkspaceLayout({ children }: { children: ReactNode }) {
  const { ready, token, user, signOut } = useAuth();
  const router = useRouter();
  const path = usePathname();

  useEffect(() => {
    if (ready && !token) router.replace('/login?next=' + encodeURIComponent(path + window.location.search));
  }, [ready, token, path, router]);

  if (!ready || !token) return null; // nothing of the workspace renders for a signed-out visitor
  return (
    <>
      <p className="muted small account">
        {user?.email}{' '}
        <button type="button" className="link-quiet" onClick={signOut}>Sign out</button>
      </p>
      <RequireConfig>{children}</RequireConfig>
    </>
  );
}
