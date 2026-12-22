'use client';

import Link from 'next/link';
import type { ReactNode } from 'react';
import Icon from '@/components/Icon';
import { useConfig } from '@/lib/configContext';

/** True when `public-config.screens` lists the screen. The service decides which optional screens exist. */
export const useScreen = (name: string) => !!useConfig()?.screens?.includes(name);

/** Renders the screen, or says plainly that this service does not offer it. */
export default function RequireScreen({ name, children }: { name: string; children: ReactNode }) {
  const on = useScreen(name);
  if (on) return <>{children}</>;
  return (
    <div className="card state-page state-card">
      <div className="inner">
        <span className="empty-icon"><Icon name="cloud-off" /></span>
        <h1>Not available</h1>
        <p>This screen is not available on this service.</p>
        <Link className="btn" href="/workspace/">Upload</Link>
      </div>
    </div>
  );
}

/** "See plans" after a `trial_exhausted` message. Nothing when the service has no plans screen. */
export function PlansLink() {
  if (!useScreen('plans')) return null;
  return <>{' '}<Link className="link" href="/workspace/plans/">See plans</Link></>;
}
