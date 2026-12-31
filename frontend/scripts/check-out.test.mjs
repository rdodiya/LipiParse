// Tests for scripts/check-out.mjs: builds a tiny valid site in a temp folder, then breaks one thing at a time.
import { randomBytes } from 'node:crypto';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { FORBIDDEN, checkOut } from './check-out.mjs';

const CSP = "default-src 'self'; script-src 'self' 'unsafe-inline'; connect-src 'self' https://api.example.org";
const HEAD_LINKS =
  '<meta property="og:image" content="https://x.test/base/og.png"/><link rel="icon" href="/base/icon.svg" type="image/svg+xml"/>' +
  '<link rel="icon" href="/base/icon-32.png" type="image/png" sizes="32x32"/><link rel="apple-touch-icon" href="/base/apple-touch-icon.png"/>';
const page = (title, csp = CSP, extra = '') =>
  `<!DOCTYPE html><html><head><meta http-equiv="Content-Security-Policy" content="${csp.replaceAll("'", '&#x27;')}"/>` +
  `<title>${title}</title><meta name="description" content="d"/><link rel="canonical" href="https://x.test/"/>${extra}</head><body>${title}</body></html>`;
const ld = (type) => `<script type="application/ld+json">${JSON.stringify({ '@context': 'https://schema.org', '@type': type })}</script>`;
const LD = ld('SoftwareApplication') + ld('Organization');
const NOINDEX ='<meta name="robots" content="noindex, nofollow"/>';

const PRIVACY_OK = 'Privacy: kept for 30 days. Your file, and everything read from it, is stored encrypted.';

let dir;
const put = (rel, body) => {
  mkdirSync(dirname(join(dir, rel)), { recursive: true });
  writeFileSync(join(dir, rel), body);
};
const site = () => {
  dir = mkdtempSync(join(tmpdir(), 'check-out-'));
  put('index.html', page('Home', CSP, HEAD_LINKS + LD));
  put('404.html', page('Not found'));
  put('config.json', '{"apiBase":"https://api.example.org"}');
  put('workspace/job/index.html', page('Job'));
  put('workspace/index.html', page('Workspace', CSP, NOINDEX));
  put('login/index.html', page('Sign in', CSP, NOINDEX));
  put('sitemap.xml', '<urlset><url><loc>https://x.test/privacy/</loc></url><url><loc>https://x.test/terms/</loc></url></urlset>');
  put('robots.txt', 'Sitemap: https://x.test/sitemap.xml');
  put('privacy/index.html', page(PRIVACY_OK));
  put('terms/index.html', page('Terms'));
  put('convert/pdf-to-excel/index.html', page('Convert'));
  for (const f of ['icon.svg', 'icon-32.png', 'apple-touch-icon.png', 'og.png']) put(f, 'x');
};
afterEach(() => dir && rmSync(dir, { recursive: true, force: true }));

describe('checkOut', () => {
  it('passes a valid site', () => {
    site();
    expect(checkOut(dir)).toEqual([]);
  });

  it('fails when the privacy page has the footer text but not the body sentence', () => {
    site();
    put('privacy/index.html', page('Privacy: kept for 30 days. Your file is stored encrypted.'));
    expect(checkOut(dir).join('\n')).toMatch(/Your file, and everything read from it, is stored encrypted/);
  });

  it('fails when the privacy page says "not encrypted at rest"', () => {
    site();
    put('privacy/index.html', page(`${PRIVACY_OK} Files are not encrypted at rest.`));
    expect(checkOut(dir).join('\n')).toMatch(/not encrypted at rest/);
  });

  it('fails when the privacy page says "not yet encrypted"', () => {
    site();
    put('privacy/index.html', page(`${PRIVACY_OK} Extracted text is not yet encrypted.`));
    expect(checkOut(dir).join('\n')).toMatch(/not yet encrypted/);
  });

  it('fails when og:image is relative or the og image or an icon file is missing', () => {
    site();
    put('index.html', page('Home', CSP, HEAD_LINKS.replace('https://x.test/base/og.png', '/base/og.png')));
    expect(checkOut(dir).join('\n')).toMatch(/og:image must be an absolute URL/);
    site();
    rmSync(join(dir, 'icon-32.png'));
    expect(checkOut(dir).join('\n')).toMatch(/missing out\/icon-32\.png[\s\S]*icon-32\.png.*not in out/);
  });

  it('fails when the home page JSON-LD is missing, is not valid JSON, or claims an offer or ratings', () => {
    site();
    put('index.html', page('Home', CSP, HEAD_LINKS));
    expect(checkOut(dir).join('\n')).toMatch(/missing SoftwareApplication[\s\S]*missing Organization/);
    put('index.html', page('Home', CSP, `${HEAD_LINKS}${LD}<script type="application/ld+json">{"@type": </script>`));
    expect(checkOut(dir).join('\n')).toMatch(/not valid JSON/);
    put('index.html', page('Home', CSP, `${HEAD_LINKS}${LD}<script type="application/ld+json">{"@type":"Product","aggregateRating":{}}</script>`));
    expect(checkOut(dir).join('\n')).toMatch(/must not carry offers, ratings or reviews/);
  });

  it('fails when sign-in or the workspace can be indexed, or the sitemap lists them or leaves out terms', () => {
    site();
    put('login/index.html', page('Sign in'));
    expect(checkOut(dir).join('\n')).toMatch(/login\/index\.html: missing.*noindex/);
    site();
    put('sitemap.xml', '<urlset><url><loc>https://x.test/privacy/</loc></url><url><loc>https://x.test/login/</loc></url></urlset>');
    const errors = checkOut(dir).join('\n');
    expect(errors).toMatch(/must list the terms page/);
    expect(errors).toMatch(/must not list sign-in or workspace/);
  });

  it('fails when any file names Google Fonts', () => {
    site();
    put('_next/static/chunks/a.css', '@import url(https://fonts.googleapis.com/css2?family=Inter);');
    expect(checkOut(dir).join('\n')).toMatch(/forbidden text.*a\.css/);
  });

  it('fails when index.html or 404.html has no CSP meta tag', () => {
    site();
    put('index.html', '<html><head><title>Home</title></head></html>');
    put('404.html', '<html><head></head></html>');
    const errors = checkOut(dir).join('\n');
    expect(errors).toMatch(/index\.html.*Content-Security-Policy/);
    expect(errors).toMatch(/404\.html.*Content-Security-Policy/);
  });

  it('fails when the CSP does not allow the apiBase origin, or allows eval', () => {
    site();
    put('config.json', '{"apiBase":"https://other.example.org"}');
    expect(checkOut(dir).join('\n')).toMatch(/connect-src.*other\.example\.org.*NEXT_PUBLIC_API_ORIGIN/);
    site();
    put('index.html', page('Home', `${CSP}; script-src 'unsafe-eval'`));
    expect(checkOut(dir).join('\n')).toMatch(/unsafe-eval/);
  });

  it('fails when config.json holds more than apiBase and contactEmail', () => {
    site();
    put('config.json', '{"apiBase":"https://api.example.org","googleClientId":"x"}');
    expect(checkOut(dir).join('\n')).toMatch(/only apiBase/);
  });

  it('allows an empty or plain contactEmail, and rejects anything else in it', () => {
    site();
    put('config.json', '{"apiBase":"https://api.example.org","contactEmail":""}');
    expect(checkOut(dir)).toEqual([]);
    put('config.json', '{"apiBase":"https://api.example.org","contactEmail":"hello@example.org"}');
    expect(checkOut(dir)).toEqual([]);
    put('config.json', '{"apiBase":"https://api.example.org","contactEmail":"a@b.org?cc=x@y.org"}');
    expect(checkOut(dir).join('\n')).toMatch(/contactEmail/);
  });

  it.each(['http://localhost:8000', 'https://localhost', 'http://127.0.0.1:8000', 'https://127.1.2.3', 'https://[::1]:8000', 'http://api.example.org', 'https://0.0.0.0'])(
    'fails a deploy build when apiBase is %s, unless the dev override is set',
    (apiBase) => {
      site();
      const origin = new URL(apiBase).origin;
      put('config.json', JSON.stringify({ apiBase }));
      put('index.html', page('Home', CSP.replace('https://api.example.org', origin), HEAD_LINKS + LD)); // the CSP matches, so only the new rule fires
      expect(checkOut(dir).join('\n')).toMatch(/apiBase .* must be an https URL on a public host/);
      expect(checkOut(dir, { allowLocalApi: true })).toEqual([]);
    },
  );

  it.each([
    ['client_secret', 'var a = "client_secret";'],
    ['a private key header', '-----BEGIN RSA PRIVATE KEY-----'],
    ['a private registry host', 'https://artifactory.example.com/x'],
    ['the client company name, in any case', FORBIDDEN.at(-1).source.toUpperCase()], // never spelled out in a test
  ])('fails when a file contains %s', (_name, body) => {
    site();
    put('_next/static/chunks/a.js', body);
    expect(checkOut(dir).join('\n')).toMatch(/forbidden text/);
  });

  it('fails when the first-load JS of / is over budget', () => {
    site();
    // Random bytes do not gzip, so this is over 250 KB compressed.
    const noise = randomBytes(300 * 1024);
    put('_next/static/chunks/big.js', noise);
    put('index.html', page('Home').replace('</head>', '<script src="/_next/static/chunks/big.js" async=""></script></head>'));
    expect(checkOut(dir).join('\n')).toMatch(/first-load JS.*budget/);
  });
});
