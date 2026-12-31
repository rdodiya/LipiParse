// Asserts the generated static site in out/. Run after `next build`. Also imported by check-out.test.mjs.
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { gzipSync } from 'node:zlib';

const BUDGET_KB = 250; // first-load JS of "/", gzip
// Text that must never be in a public site: OAuth secrets, key material, the private registry host, client names (PRD 8.4).
// Google Fonts too: the fonts are served by the site itself, so no page, style sheet or script may name those hosts.
const FORBIDDEN = [/client_secret/i, /-----BEGIN [A-Z ]*PRIVATE KEY-----/, /artifactory/i, /fonts\.g(oogleapis|static)\.com/i, /navaera/i];

const walk = (d) => readdirSync(d).flatMap((n) => {
  const p = join(d, n);
  return statSync(p).isDirectory() ? walk(p) : [p];
});

/** The CSP in the page's <meta http-equiv>, or null. React writes ' as &#x27;. */
function cspOf(html) {
  const tag = /<meta\b[^>]*http-equiv="Content-Security-Policy"[^>]*>/i.exec(html)?.[0];
  const content = tag && /content="([^"]*)"/i.exec(tag)?.[1];
  return content == null ? null : content.replaceAll('&#x27;', "'").replaceAll('&quot;', '"').replaceAll('&amp;', '&');
}

export { FORBIDDEN }; // the test builds its company-name case from this, so the name is spelled out only above

const LOOPBACK = /^(localhost|.*\.localhost|127(\.\d+){3}|0\.0\.0\.0|\[?::1?\]?|\[::ffff:7f[0-9a-f:]*\])$/i;
const ALLOW_LOCAL_API_ENV = 'CHECK_OUT_ALLOW_LOCAL_API';

/**
 * Returns a list of problems with the site in `out` (empty when it is fine).
 * `allowLocalApi` (env CHECK_OUT_ALLOW_LOCAL_API=1 on the command line) lets a dev build point at http or loopback.
 */
export function checkOut(out, { allowLocalApi = false } = {}) {
  const errors = [];
  const read = (f) => (existsSync(join(out, f)) ? readFileSync(join(out, f), 'utf8') : '');

  for (const f of ['index.html', '404.html', 'config.json', 'workspace/job/index.html', 'sitemap.xml', 'robots.txt', 'privacy/index.html', 'terms/index.html', 'login/index.html', 'workspace/index.html', 'icon.svg', 'icon-32.png', 'apple-touch-icon.png', 'og.png']) {
    if (!existsSync(join(out, f))) errors.push(`missing out/${f}`);
  }

  // Previews and icons: og:image is an absolute URL to og.png, and every icon link names a file that is in out/ (the base path is not known here, so by file name).
  const home = read('index.html');
  const ogImage = /<meta property="og:image" content="([^"]*)"/.exec(home)?.[1];
  if (!ogImage || !/^https?:\/\/[^/]+\/(.*\/)?og\.png$/.test(ogImage)) errors.push(`index.html: og:image must be an absolute URL ending /og.png, got ${ogImage}`);
  for (const [tag] of home.matchAll(/<link rel="(?:icon|apple-touch-icon)"[^>]*>/g)) {
    const href = /href="([^"]*)"/.exec(tag)?.[1] ?? '';
    if (!existsSync(join(out, href.split('/').pop()))) errors.push(`index.html: ${tag} names a file that is not in out/`);
  }
  if (!/<link rel="apple-touch-icon"/.test(home)) errors.push('index.html: missing apple-touch-icon link');
  // Structured data: every JSON-LD block on the home page parses, and it holds a SoftwareApplication and an Organization, with
  // no Offer (prices are not set) and no ratings or reviews (none exist).
  const ld = [...home.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].map((m) => m[1]);
  const types = [];
  for (const body of ld) {
    try {
      const data = JSON.parse(body);
      types.push(data['@type']);
      if (/"(offers|aggregateRating|review)"/.test(body)) errors.push(`index.html: JSON-LD must not carry offers, ratings or reviews`);
    } catch (e) {
      errors.push(`index.html: JSON-LD is not valid JSON: ${e.message}`);
    }
  }
  for (const t of ['SoftwareApplication', 'Organization']) if (!types.includes(t)) errors.push(`index.html: missing ${t} JSON-LD`);
  // Not for search engines: sign-in and the workspace say noindex, and the sitemap leaves them out and lists terms.
  for (const f of ['login/index.html', 'workspace/index.html']) {
    if (!/<meta name="robots" content="[^"]*noindex/.test(read(f))) errors.push(`${f}: missing <meta name="robots" content="noindex">`);
  }
  const sitemap = read('sitemap.xml');
  if (!/<loc>[^<]*\/terms\/<\/loc>/.test(sitemap)) errors.push('sitemap.xml must list the terms page');
  if (/<loc>[^<]*\/(login|workspace)\/[^<]*<\/loc>/.test(sitemap)) errors.push('sitemap.xml must not list sign-in or workspace pages');

  const privacy = read('privacy/index.html');
  // The body sentence is required: the footer's short form alone would also pass a page that dropped the body sentence.
  for (const s of ['kept for 30 days', 'Your file, and everything read from it, is stored encrypted']) {
    if (!privacy.includes(s)) errors.push(`privacy/index.html must say "${s}"`);
  }
  for (const bad of ['not encrypted at rest', 'not yet encrypted']) {
    if (privacy.includes(bad)) errors.push(`privacy/index.html must not say "${bad}"`);
  }
  if (!/<loc>[^<]*\/privacy\/<\/loc>/.test(read('sitemap.xml'))) errors.push('sitemap.xml must list the privacy page');
  if (!/^Sitemap: https?:\/\//m.test(read('robots.txt'))) errors.push('robots.txt must point at the sitemap');

  // Every content page needs a non-empty <title> and a <meta name="description">; at least one convert page must exist.
  const convert = existsSync(join(out, 'convert')) ? readdirSync(join(out, 'convert')).filter((n) => existsSync(join(out, 'convert', n, 'index.html'))) : [];
  if (!convert.length) errors.push('no convert/*/index.html');
  for (const n of convert) {
    const html = read(`convert/${n}/index.html`);
    if (!/<title>[^<]+<\/title>/.test(html)) errors.push(`convert/${n}: empty or missing <title>`);
    if (!/<meta name="description" content="[^"]+"/.test(html)) errors.push(`convert/${n}: missing <meta name="description">`);
    if (!/<link rel="canonical" href="https?:\/\/[^"]+"/.test(html)) errors.push(`convert/${n}: missing canonical link`);
  }

  let apiBase;
  try {
    const config = JSON.parse(read('config.json'));
    // apiBase, plus the optional contactEmail for the firms enquiry form ('' = not set up). Nothing else: the file is public.
    const keys = Object.keys(config);
    if (!keys.includes('apiBase') || keys.some((k) => k !== 'apiBase' && k !== 'contactEmail')) {
      errors.push(`config.json must hold only apiBase and an optional contactEmail, got [${keys}]`);
    }
    if ('contactEmail' in config && (typeof config.contactEmail !== 'string' || (config.contactEmail !== '' && !/^[A-Za-z0-9._+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$/.test(config.contactEmail)))) {
      errors.push('config.json contactEmail must be empty or a plain email address');
    }
    apiBase = config.apiBase;
  } catch (e) {
    errors.push(`config.json unreadable: ${e.message}`);
  }

  // Security: every page carries the CSP (a page without one is unprotected), and it lets the page reach the configured API.
  const files = existsSync(out) ? walk(out) : [];
  for (const p of files.filter((f) => f.endsWith('.html'))) {
    const rel = p.slice(out.length + 1).replaceAll('\\', '/');
    const csp = cspOf(readFileSync(p, 'utf8'));
    if (csp === null) {
      errors.push(`${rel}: missing <meta http-equiv="Content-Security-Policy">`);
      continue;
    }
    if (csp.includes('unsafe-eval')) errors.push(`${rel}: CSP must not allow 'unsafe-eval'`);
    if (rel === 'index.html' && typeof apiBase === 'string') {
      const connect = /(?:^|;)\s*connect-src ([^;]*)/.exec(csp)?.[1].split(/\s+/) ?? [];
      let origin;
      try {
        const url = new URL(apiBase);
        origin = url.origin;
        if (!allowLocalApi && (url.protocol !== 'https:' || LOOPBACK.test(url.hostname))) {
          errors.push(`config.json apiBase ${apiBase} must be an https URL on a public host (set ${ALLOW_LOCAL_API_ENV}=1 for a development build)`);
        }
      } catch { errors.push(`config.json apiBase is not a URL: ${apiBase}`); }
      if (origin && !connect.includes(origin)) {
        errors.push(`CSP connect-src does not allow apiBase ${origin}; build with NEXT_PUBLIC_API_ORIGIN=${origin}`);
      }
    }
  }

  for (const p of files) {
    const text = readFileSync(p).toString('latin1');
    for (const re of FORBIDDEN) {
      if (re.test(text)) errors.push(`forbidden text ${re} found in ${p.slice(out.length + 1)}`);
    }
  }

  // Bundle budget: the scripts that index.html loads, compressed.
  let bytes = 0;
  for (const [, src] of read('index.html').matchAll(/<script\b[^>]*\bsrc="([^"]+)"/g)) {
    const i = src.indexOf('/_next/');
    const file = i === -1 ? null : join(out, src.slice(i + 1));
    if (file && existsSync(file)) bytes += gzipSync(readFileSync(file)).length;
  }
  if (bytes > BUDGET_KB * 1024) errors.push(`first-load JS of / is ${(bytes / 1024).toFixed(0)} KB gzip, over the ${BUDGET_KB} KB budget`);
  return errors;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const out = join(dirname(fileURLToPath(import.meta.url)), '..', 'out');
  if (!existsSync(out)) {
    console.error('FAIL: out/ is missing (run `npm run build` first)');
    process.exit(1);
  }
  const errors = checkOut(out, { allowLocalApi: process.env[ALLOW_LOCAL_API_ENV] === '1' });
  if (errors.length) {
    console.error('FAIL:\n- ' + errors.join('\n- '));
    process.exit(1);
  }
  console.log('PASS: out/ is a valid static site');
}
