'use client';

import { useState } from 'react';
import type { User } from '@/lib/auth';

/** The Google account photo, or the email's first letter when there is none or it fails to load. Decorative: the email is always written beside it. */
export default function Avatar({ user, large }: { user: User; large?: boolean }) {
  const [failed, setFailed] = useState<string | null>(null); // the URL that failed, so a new photo gets its own try
  const photo = user.picture && user.picture !== failed ? user.picture : null;
  return (
    <span className={large ? 'avatar avatar-lg' : 'avatar'} aria-hidden="true">
      {(user.email[0] ?? '?').toUpperCase()}
      {photo && <img src={photo} alt="" referrerPolicy="no-referrer" onError={() => setFailed(photo)} />}
    </span>
  );
}

/** Photo (or initial) and email, as shown in the header, sidebar and menu. */
export function Who({ user, className = 'who', title }: { user: User; className?: string; title?: string }) {
  return (
    <span className={className} title={title}>
      <Avatar user={user} />
      <span>{user.email}</span>
    </span>
  );
}
