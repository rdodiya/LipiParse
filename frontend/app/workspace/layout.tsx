'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, type ReactNode } from 'react';
import { useAuth } from '@/lib/auth';
import { RequireConfig, useConfig } from '@/lib/configContext';
import { setCurrentJob, useCurrentJob } from '@/lib/currentJob';

const icon = {
  upload: 'M8 11V2.5M4.5 6L8 2.5 11.5 6M2.5 13.5h11',
  file: 'M3.5 1.5h6l3 3v10h-9z M9.5 1.5v3h3',
  search: 'M10.5 10.5L14 14M11.5 7a4.5 4.5 0 11-9 0 4.5 4.5 0 019 0z',
  templates: 'M3.5 1.5h9v13h-9z M6 5h4M6 8h4M6 11h2',
  compare: 'M2.5 5.5h9M9 3l2.5 2.5L9 8M13.5 10.5h-9M7 8l-2.5 2.5L7 13',
  plans: 'M2 4.5h12v8H2z M2 7.5h12M4.5 10.5h2',
  settings: 'M2.5 4.5H8M11 4.5h2.5M8 4.5a1.5 1.5 0 103 0 1.5 1.5 0 10-3 0zM2.5 11.5H5M8 11.5h5.5M5 11.5a1.5 1.5 0 103 0 1.5 1.5 0 10-3 0z',
};
const Icon = ({ d }: { d: string }) => (
  <svg className="i" viewBox="0 0 16 16" aria-hidden="true">
    <path d={d} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

const trim = (p: string) => p.replace(/\/+$/, '');

/** Client-side guard (static export has no middleware). Sends signed-out users to login and back to the same page. */
export default function WorkspaceLayout({ children }: { children: ReactNode }) {
  const { ready, token, user, signOut } = useAuth();
  const router = useRouter();
  const path = usePathname();
  const currentJob = useCurrentJob();
  const screens = useConfig()?.screens ?? [];

  useEffect(() => {
    if (ready && !token) router.replace('/login?next=' + encodeURIComponent(path + window.location.search));
  }, [ready, token, path, router]);

  // Opening a job (also by deep link or refresh) makes it the current one.
  useEffect(() => {
    const id = trim(path) === '/workspace/job' ? new URLSearchParams(window.location.search).get('id') : null;
    if (token && id) setCurrentJob(id);
  }, [token, path]);

  if (!ready || !token) return null; // nothing of the workspace renders for a signed-out visitor

  const here = trim(path);
  const item = (href: string, label: string, d: string, active: boolean) => (
    <Link href={href} aria-current={active ? 'page' : undefined} className={active ? 'on' : undefined}>
      <Icon d={d} />{label}
    </Link>
  );

  return (
    <div className="shell">
      <aside className="side" aria-label="Workspace">
        <nav aria-label="Workspace">
          {item('/workspace/', 'Upload', icon.upload, here === '/workspace')}
          {currentJob ? (
            item(`/workspace/job/?id=${encodeURIComponent(currentJob)}`, 'Current job', icon.file, here === '/workspace/job')
          ) : (
            <span className="nav-off" aria-disabled="true" title="Upload a file to start a job">
              <Icon d={icon.file} />Current job
            </span>
          )}
          {item('/workspace/history/', 'History and search', icon.search, here === '/workspace/history')}
          {/* Optional screens: the service lists the ones it offers in public-config.screens. */}
          {screens.includes('templates') && item('/workspace/templates/', 'Templates', icon.templates, here === '/workspace/templates')}
          {screens.includes('compare') && item('/workspace/compare/', 'Compare ledgers', icon.compare, here === '/workspace/compare')}
          {screens.includes('plans') && item('/workspace/plans/', 'Plans', icon.plans, here === '/workspace/plans')}
          {item('/workspace/settings/', 'Settings', icon.settings, here === '/workspace/settings')}
        </nav>
        <p className="side-foot muted small">
          {user?.email}{' '}
          <button type="button" className="link-quiet" onClick={signOut}>Sign out</button>
        </p>
      </aside>
      <div className="shell-main">
        <RequireConfig>{children}</RequireConfig>
      </div>
    </div>
  );
}
