'use client';

import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState, type ReactNode } from 'react';
import { Who } from '@/components/Avatar';
import Icon from '@/components/Icon';
import Usage from '@/components/Usage';
import WorkspaceNav from '@/components/WorkspaceNav';
import { useAuth } from '@/lib/auth';
import { RequireConfig } from '@/lib/configContext';
import { setCurrentJob } from '@/lib/currentJob';

const trim = (p: string) => p.replace(/\/+$/, '');
const SIDE_KEY = 'lp-side'; // 'collapsed' | 'expanded', kept in localStorage; narrow screens use the menu sheet and ignore it
const storedCollapsed = () => {
  try { return localStorage.getItem(SIDE_KEY) === 'collapsed'; } catch { return false; } // no storage (or server render): expanded
};

/** Client-side guard (static export has no middleware). Sends signed-out users to login and back to the same page.
 * app/workspace/layout.tsx wraps it: a client component cannot export the page's metadata. */
export default function WorkspaceShell({ children }: { children: ReactNode }) {
  const { ready, token, user, signOut } = useAuth();
  const router = useRouter();
  const path = usePathname();
  // Nothing of the shell renders until `ready` (after hydration), so reading storage in the initializer cannot mismatch the server's HTML.
  const [collapsed, setCollapsed] = useState(storedCollapsed);
  const toggleSide = () => {
    setCollapsed(!collapsed);
    try { localStorage.setItem(SIDE_KEY, collapsed ? 'expanded' : 'collapsed'); } catch { /* storage blocked: lasts until reload */ }
  };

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
    <div className="shell" data-side={collapsed ? 'collapsed' : undefined}>
      <aside className="side" aria-label="Workspace">
        <div className="side-top">
          {/* One name whatever the state (aria-expanded carries it); the tooltip says what a click does. */}
          <button type="button" className="btn btn-ghost btn-icon" aria-label="Sidebar" aria-expanded={!collapsed} title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={toggleSide}>
            <Icon name="right" />
          </button>
        </div>
        <WorkspaceNav compact={collapsed} />
        <div className="side-foot">
          <Usage />
          {user &&<Who user={user} title={collapsed ? user.email : undefined} />}
          <button type="button" className="sign-out" title={collapsed ? 'Sign out' : undefined} onClick={signOut}><Icon name="out" /><span className="side-text">Sign out</span></button>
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
