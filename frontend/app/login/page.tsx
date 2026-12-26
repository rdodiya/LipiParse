'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useState } from 'react';
import GoogleSignIn from '@/components/GoogleSignIn';
import Icon, { Logo } from '@/components/Icon';
import Mark from '@/components/Mark';
import { safeNext, useAuth } from '@/lib/auth';
import { RequireConfig, useConfig } from '@/lib/configContext';
import { hasDrafts } from '@/lib/drafts';

function SignInOptions() {
  const config = useConfig();
  const { signIn } = useAuth();
  const [gsiFailed, setGsiFailed] = useState(false);
  if (!config) return null; // RequireConfig guarantees it; narrows the type
  if (!config.googleClientId && !config.devLogin) {
    return <p className="muted">Sign-in is not set up on this server yet.</p>;
  }
  const { trial } = config;
  return (
    <>
      {trial && Number.isInteger(trial.scans) && Number.isInteger(trial.pages) && (
        <p className="muted">
          {`The free trial includes ${trial.scans} scan${trial.scans === 1 ? '' : 's'} of up to ${trial.pages} page${trial.pages === 1 ? '' : 's'} each.`}
        </p>
      )}
      {config.googleClientId && (
        <GoogleSignIn clientId={config.googleClientId} onCredential={signIn} onError={() => setGsiFailed(true)} />
      )}
      {gsiFailed && (
        <p role="alert" className="msg-fail"><Mark kind="fail" />Google sign-in could not be loaded. Check your connection and reload the page.</p>
      )}
      {config.devLogin && (
        <button type="button" className="btn btn-primary btn-lg" onClick={() => signIn('dev-token')}>
          Continue as dev user
        </button>
      )}
    </>
  );
}

function Login() {
  const router = useRouter();
  const next = safeNext(useSearchParams().get('next')) ?? '/workspace/';
  const { ready, token } = useAuth();
  // Read after mount: the prerendered page has no edits to mention.
  const [kept, setKept] = useState(false);
  useEffect(() => setKept(hasDrafts()), []);
  // Covers both a fresh sign-in and arriving here already signed in.
  useEffect(() => {
    if (ready && token) router.replace(next);
  }, [ready, token, next, router]);

  return (
    <div className="auth">
      <div className="auth-inner">
        <div className="card auth-card">
          <div className="card-header">
            <Logo className="logo auth-logo" />
            <h1>Sign in</h1>
            <p className="card-description">Use your Google account</p>
          </div>
          <div className="card-content">
            {kept && <p role="status">You have edits that are not saved. Sign in with the same Google account to get them back.</p>}
            <RequireConfig>
              <SignInOptions />
            </RequireConfig>
          </div>
        </div>
        <div className="keep">
          <Icon name="lock" />
          <p>
            <span className="strong">What we keep.</span> The files and results of your jobs for 30 days, stored encrypted, and the ID Google gives your account.
            You can delete any job at once from History. Read the <Link className="link" href="/privacy/">privacy notes</Link> and the <Link className="link" href="/terms/">terms</Link>.
          </p>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  // useSearchParams needs a Suspense boundary in a static export.
  return (
    <Suspense>
      <Login />
    </Suspense>
  );
}
