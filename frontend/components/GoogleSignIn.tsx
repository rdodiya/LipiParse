'use client';

import { useEffect, useRef } from 'react';

// Thin wrapper over Google Identity Services. The script is loaded on demand, only when a client id is configured.
// The client id is public (it comes from the API's /public-config); there is no secret in this repo.
interface Gsi {
  accounts: {
    id: {
      initialize(o: { client_id: string; callback: (r: { credential: string }) => void }): void;
      renderButton(el: HTMLElement, o: Record<string, string>): void;
    };
  };
}
const SRC = 'https://accounts.google.com/gsi/client';

let loading: Promise<Gsi> | undefined;
function loadGsi(): Promise<Gsi> {
  loading ??= new Promise<Gsi>((resolve, reject) => {
    const s = document.createElement('script');
    s.src = SRC;
    s.async = true;
    s.onload = () => resolve((window as unknown as { google: Gsi }).google);
    s.onerror = () => {
      loading = undefined; // allow a retry
      reject(new Error('Google sign-in could not be loaded.'));
    };
    document.head.append(s);
  });
  return loading;
}

export default function GoogleSignIn({
  clientId,
  onCredential,
  onError,
}: {
  clientId: string;
  onCredential: (idToken: string) => void;
  onError: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  // Keep the latest callbacks without re-initialising Google's button on every render.
  const cb = useRef({ onCredential, onError });
  cb.current = { onCredential, onError };

  useEffect(() => {
    let live = true;
    loadGsi().then(
      (google) => {
        if (!live || !box.current) return;
        google.accounts.id.initialize({ client_id: clientId, callback: (r) => cb.current.onCredential(r.credential) });
        google.accounts.id.renderButton(box.current, { theme: 'outline', size: 'large', text: 'continue_with', shape: 'rectangular' });
      },
      () => live && cb.current.onError(),
    );
    return () => { live = false; };
  }, [clientId]);

  return <div ref={box} />;
}
