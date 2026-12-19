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
