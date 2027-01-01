// Content-Security-Policy for the root layout's <meta http-equiv>. GitHub Pages cannot set headers, so a meta tag is all there is.
// A meta tag cannot carry frame-ancestors, report-uri or sandbox; those are not used here.
//
// Known ceiling: script-src needs 'unsafe-inline'. Next's static export inlines its bootstrap scripts and the layout has a
// theme pre-paint script, and a static host cannot issue per-request nonces. Tighten with hashes if the build ever emits them.

const GOOGLE_SIGN_IN = 'https://accounts.google.com/gsi/';
const CF_BEACON_SCRIPT = 'https://static.cloudflareinsights.com/beacon.min.js';
const CF_BEACON_CONNECT = 'https://cloudflareinsights.com';
/** Where Google account photos (the ID token's `picture` claim) are served. lib/auth.tsx shows a photo only from this host.
 * Ceiling: an account whose photo is on another Google host shows its initial instead. */
export const GOOGLE_PHOTO_HOST = 'lh3.googleusercontent.com';

/** `dev` adds what `next dev` needs (eval for React's debugging, a websocket for hot reload). The static export never has it. */
export function buildCsp({ apiOrigin, dev }: { apiOrigin: string; dev: boolean }): string {
  let api: string;
  try {
    api = new URL(apiOrigin).origin;
    if (api === 'null') throw new Error('not an http(s) origin');
  } catch {
    throw new Error(`NEXT_PUBLIC_API_ORIGIN must be an origin such as https://api.example.org, got "${apiOrigin}"`);
  }
  const directives: Record<string, string[]> = {
    'default-src': ["'self'"],
    'script-src': ["'self'", "'unsafe-inline'", `${GOOGLE_SIGN_IN}client`, CF_BEACON_SCRIPT, ...(dev ? ["'unsafe-eval'"] : [])],
    'style-src': ["'self'", "'unsafe-inline'", `${GOOGLE_SIGN_IN}style`],
    'font-src': ["'self'"],
    'img-src': ["'self'", 'blob:', 'data:', `https://${GOOGLE_PHOTO_HOST}`],
    'connect-src': ["'self'", api, GOOGLE_SIGN_IN, CF_BEACON_CONNECT, ...(dev ? ['ws://localhost:*'] : [])],
    'frame-src': ['blob:', GOOGLE_SIGN_IN],
    'object-src': ["'none'"],
    'base-uri': ["'self'"],
    'form-action': ["'self'"],
  };
  return Object.entries(directives).map(([name, values]) => `${name} ${values.join(' ')}`).join('; ');
}

/** The API origin the built site may call. It must match `apiBase` in public/config.json (`npm run check:out` checks this). */
export const API_ORIGIN = process.env.NEXT_PUBLIC_API_ORIGIN || 'http://localhost:8000';
