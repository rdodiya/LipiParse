'use client';

import { usePathname, useRouter } from 'next/navigation';
import { useEffect, type ReactNode } from 'react';
import { Who } from '@/components/Avatar';
import Icon from '@/components/Icon';
import WorkspaceNav from '@/components/WorkspaceNav';
import { useAuth } from '@/lib/auth';
import { RequireConfig } from '@/lib/configContext';
import { setCurrentJob } from '@/lib/currentJob';

const trim = (p: string) => p.replace(/\/+$/, '');

/** Client-side guard (static export has no middleware). Sends signed-out users to login and back to the same page. */
export default function WorkspaceLayout({ children }: { children: ReactNode }) {
  const { ready, token, user, signOut } = useAuth();
  const router = useRouter();
  const path = usePathname();

  useEffect(() => {
    if (ready && !token) router.replace('/login?next=' + encodeURIComponent(path + window.location.search));
  }, [ready, token, path, router]);

  // Opening a job (also by deep link or refresh) makes it the current one.
  useEffect(() => {
    const id = trim(path) === '/workspace/job' ? new URLSearchParams(window.location.search).get('id') : null;
    if (token && id) setCurrentJob(id);
  }, [token, path]);

  if (!ready || !token) return null; // nothing of the workspace renders for a signed-out visitor

  return (
    <div className="shell">
      <aside className="side" aria-label="Workspace">
        <WorkspaceNav />
        <div className="side-foot">
          {user && <Who user={user} />}
          <button type="button" className="sign-out" onClick={signOut}><Icon name="out" />Sign out</button>
        </div>
      </aside>
      <div className="shell-main">
        <div className="view">
          <RequireConfig>{children}</RequireConfig>
        </div>
      </div>
    </div>
  );
}
