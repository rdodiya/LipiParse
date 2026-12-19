// Asserts the generated static site in out/. Run after `next build`.
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const out = join(dirname(fileURLToPath(import.meta.url)), '..', 'out');
const errors = [];

if (!existsSync(out)) {
  console.error('FAIL: out/ is missing (run `npm run build` first)');
  process.exit(1);
}

for (const f of ['index.html', '404.html', 'config.json', 'workspace/job/index.html']) {
  if (!existsSync(join(out, f))) errors.push(`missing out/${f}`);
}

for (const f of ['sitemap.xml', 'robots.txt', 'privacy/index.html']) {
  if (!existsSync(join(out, f))) errors.push(`missing out/${f}`);
}

const read = (f) => (existsSync(join(out, f)) ? readFileSync(join(out, f), 'utf8') : '');
const privacy = read('privacy/index.html');
for (const s of ['kept for 30 days', 'not encrypted at rest']) {
  if (!privacy.includes(s)) errors.push(`privacy/index.html must say "${s}"`);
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

try {
  const keys = Object.keys(JSON.parse(readFileSync(join(out, 'config.json'), 'utf8')));
  if (keys.length !== 1 || keys[0] !== 'apiBase') errors.push(`config.json keys must be only apiBase, got [${keys}]`);
} catch (e) {
  errors.push(`config.json unreadable: ${e.message}`);
}

const walk = (d) => readdirSync(d).flatMap((n) => {
  const p = join(d, n);
  return statSync(p).isDirectory() ? walk(p) : [p];
});
for (const p of walk(out)) {
  if (readFileSync(p).includes('client_secret')) errors.push(`client_secret found in ${p}`);
}

if (errors.length) {
  console.error('FAIL:\n- ' + errors.join('\n- '));
  process.exit(1);
}
console.log('PASS: out/ is a valid static site');
