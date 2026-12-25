'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import Icon, { type IconName } from '@/components/Icon';
import SlideNav from '@/components/SlideNav';
import { useConfig } from '@/lib/configContext';
import { useCurrentJob } from '@/lib/currentJob';

const trim = (p: string) => p.replace(/\/+$/, '');

/** The workspace links: in the sidebar on wide screens and in the menu sheet on narrow ones. `compact` is the collapsed (icons only) sidebar:
 * the words stay in the page for screen readers (CSS hides them) and each item gets a tooltip. */
export default function WorkspaceNav({ label = 'Workspace', onNavigate, compact }: { label?: string; onNavigate?: () => void; compact?: boolean }) {
  const here = trim(usePathname() ?? '');
  const currentJob = useCurrentJob();
  const screens = useConfig()?.screens ?? []; // optional screens: the service lists the ones it offers

  const item = (href: string, text: string, icon: IconName, path: string) => (
    <Link href={href} aria-current={here === path ? 'page' : undefined} title={compact ? text : undefined} onClick={onNavigate}>
      <Icon name={icon} /><span className="side-text">{text}</span>
    </Link>
  );
  const tools = screens.includes('templates') || screens.includes('compare');

  return (
    <SlideNav className="side-nav" aria-label={label} watch={here}>
      {item('/workspace/', 'Upload', 'upload', '/workspace')}
      {currentJob ? (
        item(`/workspace/job/?id=${encodeURIComponent(currentJob)}`, 'Current job', 'file', '/workspace/job')
      ) : (
        <span className="nav-off" aria-disabled="true" title={compact ? 'Current job: upload a file to start a job' : 'Upload a file to start a job'}>
          <Icon name="file" /><span className="side-text">Current job</span>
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
