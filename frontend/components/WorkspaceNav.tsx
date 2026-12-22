'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import Icon, { type IconName } from '@/components/Icon';
import SlideNav from '@/components/SlideNav';
import { useConfig } from '@/lib/configContext';
import { useCurrentJob } from '@/lib/currentJob';

const trim = (p: string) => p.replace(/\/+$/, '');

/** The workspace links: in the sidebar on wide screens and in the menu sheet on narrow ones. */
export default function WorkspaceNav({ label = 'Workspace', onNavigate }: { label?: string; onNavigate?: () => void }) {
  const here = trim(usePathname() ?? '');
  const currentJob = useCurrentJob();
  const screens = useConfig()?.screens ?? []; // optional screens: the service lists the ones it offers

  const item = (href: string, text: string, icon: IconName, path: string) => (
    <Link href={href} aria-current={here === path ? 'page' : undefined} onClick={onNavigate}>
      <Icon name={icon} />{text}
    </Link>
  );
  const tools = screens.includes('templates') || screens.includes('compare');

  return (
    <SlideNav className="side-nav" aria-label={label} watch={here}>
      {item('/workspace/', 'Upload', 'upload', '/workspace')}
      {currentJob ? (
        item(`/workspace/job/?id=${encodeURIComponent(currentJob)}`, 'Current job', 'file', '/workspace/job')
      ) : (
        <span className="nav-off" aria-disabled="true" title="Upload a file to start a job">
          <Icon name="file" />Current job
        </span>
      )}
      {item('/workspace/history/', 'History and search', 'history', '/workspace/history')}
      {tools && <p className="side-label">Tools</p>}
      {screens.includes('templates') && item('/workspace/templates/', 'Templates', 'templates', '/workspace/templates')}
      {screens.includes('compare') && item('/workspace/compare/', 'Compare ledgers', 'compare', '/workspace/compare')}
      <p className="side-label">Account</p>
      {screens.includes('plans') && item('/workspace/plans/', 'Plans', 'plans', '/workspace/plans')}
      {item('/workspace/settings/', 'Settings', 'settings', '/workspace/settings')}
    </SlideNav>
  );
}
