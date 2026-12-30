// Serves out/ the way GitHub Pages does, for Playwright and local checks: node scripts/serve-out.mjs --port 3000 --base /LipiParse
// A folder is served from its index.html (a missing trailing slash redirects), anything else missing gets 404.html with status 404.
// The base path must match the NEXT_PUBLIC_BASE_PATH the site was built with. Dependency-free.
import { createServer } from 'node:http';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { basename, dirname, extname, join, normalize, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const arg = (name, dflt) => {
  const i = process.argv.indexOf(`--${name}`);
  return i === -1 ? dflt : (process.argv[i + 1] ?? dflt);
};
const port = Number(arg('port', '3000'));
const base = arg('base', process.env.NEXT_PUBLIC_BASE_PATH ?? '/LipiParse').replace(/\/+$/, '');
const root = join(dirname(fileURLToPath(import.meta.url)), '..', 'out');
if (!existsSync(join(root, 'index.html'))) {
  console.error('out/index.html is missing: run `npm run build` first (with the same NEXT_PUBLIC_BASE_PATH).');
  process.exit(1);
}

const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json', '.txt': 'text/plain; charset=utf-8', '.xml': 'application/xml', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.webp': 'image/webp', '.ico': 'image/x-icon', '.woff2': 'font/woff2',
};
const isFile = (p) => existsSync(p) && statSync(p).isFile();

createServer((req, res) => {
  const { pathname } = new URL(req.url, 'http://x');
  let rel;
  try { rel = decodeURIComponent(pathname); } catch { rel = null; }
  const notFound = () => {
    res.writeHead(404, { 'Content-Type': TYPES['.html'] });
    res.end(isFile(join(root, '404.html')) ? readFileSync(join(root, '404.html')) : 'Not found');
  };
  if (rel === null || (rel !== base && !rel.startsWith(`${base}/`))) return notFound();
  rel = rel.slice(base.length) || '/';
  let file = normalize(join(root, rel));
  if (file !== root && !file.startsWith(root + sep)) return notFound(); // no path traversal
  if (existsSync(file) && statSync(file).isDirectory()) {
    if (!rel.endsWith('/')) {
      res.writeHead(301, { Location: `${base}${rel}/${new URL(req.url, 'http://x').search}` });
      return res.end();
    }
    file = join(file, 'index.html');
  }
  // Next 16.5 on Windows writes route-segment files into folders (`__next.workspace/__PAGE__.txt`) while the browser asks for
  // `__next.workspace.__PAGE__.txt`, which is what a Linux build (CI, Pages) writes. A 404 there makes soft navigation flaky,
  // so a Windows build is served the same way as a Linux one.
  const seg = /^__next\.(.+)\.txt$/.exec(basename(file));
  if (!isFile(file) && seg) file = join(dirname(file), `__next.${seg[1].replaceAll('.', '/')}.txt`);
  if (!isFile(file)) return notFound();
  res.writeHead(200, { 'Content-Type': TYPES[extname(file)] ?? 'application/octet-stream' });
  res.end(readFileSync(file));
}).listen(port, () => console.log(`serving out/ at http://localhost:${port}${base}/`));
