'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import Avatar, { Who } from '@/components/Avatar';
import Icon, { Logo } from '@/components/Icon';
import SlideNav from '@/components/SlideNav';
import WorkspaceNav from '@/components/WorkspaceNav';
import { useAuth } from '@/lib/auth';
import { PUBLIC_NAV } from '@/lib/site';

/** Light or dark. The pre-paint script in app/layout.tsx sets data-mode on <html>; this mirrors it and saves a change. */
function ModeToggle() {
  const [dark, setDark] = useState(false);
  useEffect(() => setDark(document.documentElement.dataset.mode === 'dark'), []);
  function toggle() {
    const root = document.documentElement;
    const next = root.dataset.mode === 'dark' ? 'light' : 'dark';
    root.classList.add('mode-fade'); // surfaces cross-fade for 160ms (DESIGN.md Motion 8)
    root.dataset.mode = next;
    window.setTimeout(() => root.classList.remove('mode-fade'), 200);
    try { localStorage.setItem('lp-mode', next); } catch { /* storage blocked: this visit only */ }
    setDark(next === 'dark');
  }
  return (
    <button type="button" className="btn btn-ghost btn-icon" aria-label="Dark mode" aria-pressed={dark} onClick={toggle}>
      <Icon name={dark ? 'sun' : 'moon'} />
    </button>
  );
}

const trim = (p: string) => p.replace(/\/+$/, '') || '/';

export default function SiteHeader() {
  const path = usePathname() ?? '';
  const inApp = path.startsWith('/workspace');
  const { user, signOut } = useAuth();
  const sheet = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const close = () => sheet.current?.close();

  useEffect(close, [path]); // a route change closes the menu

  const publicLinks = PUBLIC_NAV.map((l) => (
    <Link key={l.href} href={l.href} aria-current={trim(l.href) === trim(path) ? 'page' : undefined} onClick={close}>{l.label}</Link>
  ));

  return (
    <header className="top">
      <button
        type="button"
        className="btn btn-ghost btn-icon menu-btn"
        aria-label="Open menu"
        aria-haspopup="dialog"
        onClick={() => { sheet.current?.showModal(); setOpen(true); }}
      >
        <Icon name="menu" />
      </button>
      <Link className="brand" href="/" aria-label="LipiParse home">
        <Logo />
        <span>LipiParse</span>
      </Link>
      {!inApp && <SlideNav className="pub-nav" aria-label="Product" watch={path}>{publicLinks}</SlideNav>}
      <div className="top-right">
        <ModeToggle />
        {inApp ? (
          user && <Who user={user} className="user-chip" />
        ) : (
          <>
            {/* `user` is null until storage is read, so server HTML and first render agree (Sign in); a signed-in visitor sees it swap after hydration. */}
            {user ? (
              // The name stays on a phone, where the email is hidden by CSS.
              <Link href="/workspace/" className="user-chip" aria-label={`Open workspace, signed in as ${user.email}`}><Avatar user={user} /><span>{user.email}</span></Link>
            ) : (
              <Link className="btn btn-ghost hide-sm" href="/login/">Sign in</Link>
            )}
            {!user && <Link className="btn btn-primary" href="/workspace/"><Icon name="upload" />Upload a file</Link>}
          </>
        )}
      </div>

      <dialog
        ref={sheet}
        className="sheet"
        aria-label="Menu"
        onClose={() => setOpen(false)}
        onClick={(e) => e.target === e.currentTarget && close()} // a click on the backdrop
      >
        <div className="sheet-head">
          <Link className="brand" href="/" onClick={close}><Logo /><span>LipiParse</span></Link>
          <button type="button" className="btn btn-ghost btn-icon" aria-label="Close menu" onClick={close}><Icon name="x" /></button>
        </div>
        {/* Rendered only while open, so a closed menu never duplicates the page's own links. */}
        {open && (
          <div className="sheet-body">
            {inApp && user ? <WorkspaceNav label="Menu" onNavigate={close} /> : (
              <SlideNav className="side-nav" aria-label="Menu" watch={path}>
                {publicLinks}
                {!user && <Link href="/login/" onClick={close}>Sign in</Link>}
                {!user && <Link className="btn btn-primary" href="/workspace/" onClick={close}><Icon name="upload" />Upload a file</Link>}
              </SlideNav>
            )}
            {user && (
              <>
                <p className="side-label">Signed in as</p>
                <Who user={user} />
                <button type="button" className="sign-out" onClick={() => { close(); signOut(); }}><Icon name="out" />Sign out</button>
              </>
            )}
          </div>
        )}
      </dialog>
    </header>
  );
}
