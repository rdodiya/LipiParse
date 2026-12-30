// Stand-in for the LipiParse core API, for frontend development, tests and Playwright. Node `http` only, in-memory.
// Usage: node mock-core/server.mjs --port 8000 --origin http://localhost:3000 [--screens upload,history,templates] [--plans none] [--drive] [--sample-intl]
// Dev conventions: token `dev-token`; a file whose name contains "locked" needs password `secret`;
// a file whose name contains "fail" ends in a failed job.
import { createServer } from 'node:http';
import { pathToFileURL } from 'node:url';

const TOKEN = 'dev-token';
// --sample-intl: a neutral sample for the public site's screenshots. Every amount stays under 100,000, so it groups
// the same way in every locale. Row 7's balance is misread: 33,630, should be 33,530. Tests use the default sample.
const INTL = process.argv.includes('--sample-intl');
const OPENING = INTL ? 24500 : 124500;
const SAMPLE_INTL = [
  ['02 Apr', 'Card / Northwind Supplies', 1200, 0, 23300],
  ['03 Apr', 'Transfer / ગ્રાહક ચુકવણી, Riverside Co', 0, 4500, 27800],
  ['05 Apr', 'ભાડું, દુકાન નં. 4', 1800, 0, 26000],
  ['08 Apr', 'Tax payment, Q1', 945, 0, 25055],
  ['09 Apr', 'Transfer / ग्राहक भुगतान', 0, 2730, 27785],
  ['12 Apr', 'વીજળી બિલ', 255, 0, 27530],
  ['15 Apr', 'Transfer / Oakwood Traders', 0, 6000, 33630],
  ['18 Apr', 'ચેક ક્લિયરિંગ 004512', 1500, 0, 32030],
  ['21 Apr', 'Card / Corner Café', 24, 0, 32006],
  ['25 Apr', 'કર્મચારી પગાર', 4200, 0, 27806],
];
// Same sample as prototype/app.js. Row index 6 (the 7th row) has its balance misread: 213,630, should be 213,530.
const SAMPLE = INTL ? SAMPLE_INTL : [
  ['02 Apr', 'UPI / Sharma Traders', 12000, 0, 112500],
  ['03 Apr', 'NEFT / ગ્રાહક ચુકવણી, Patel & Co', 0, 45000, 157500],
  ['05 Apr', 'ભાડું, દુકાન નં. 4', 18000, 0, 139500],
  ['08 Apr', 'GST payment, CGST', 9450, 0, 130050],
  ['09 Apr', 'IMPS / मेहता टेक्सटाइल्स', 0, 27300, 157350],
  ['12 Apr', 'વીજળી બિલ', 3820, 0, 153530],
  ['15 Apr', 'NEFT / Shah Brothers', 0, 60000, 213630],
  ['18 Apr', 'ચેક ક્લિયરિંગ 004512', 15000, 0, 198530],
  ['21 Apr', 'UPI / Chai Point', 240, 0, 198290],
  ['25 Apr', 'કર્મચારી પગાર', 42000, 0, 156290],
];
const COLUMNS = [
  { field: 'date', header: 'Date' },
  { field: 'narration', header: 'Narration' },
  { field: 'debit', header: 'Debit' },
  { field: 'credit', header: 'Credit' },
  { field: 'balance', header: 'Balance' },
];
// Made-up details around the table, as the backend returns them.
const DETAILS = [
  { label: 'Account Name', value: 'Mr. A B Example', place: 'before' },
  { label: 'Address', value: '12 Some Road', place: 'before' },
  { label: 'IFSC', value: 'ABCD0000000', place: 'before' },
  { label: 'This is a computer generated statement.', value: '', place: 'after' },
];
const sampleRows = () =>
  SAMPLE.map(([date, narration, dr, cr, balance]) => ({ date, narration, debit: dr || null, credit: cr || null, balance }));

const inr = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Running-balance check: each balance equals previous balance, minus debit, plus credit. */
function runChecks(rows) {
  let prev = OPENING;
  const checks = [];
  rows.forEach((r, i) => {
    const expected = Math.round((prev - (Number(r.debit) || 0) + (Number(r.credit) || 0)) * 100) / 100;
    const ok = Math.abs(Number(r.balance) - expected) < 0.005;
    if (!ok) {
      checks.push({
        id: `balance-${i + 1}`,
        ok: false,
        row: i,
        message: `Row ${i + 1}: balance does not match. Read ${inr.format(Number(r.balance))}, expected ${inr.format(expected)}.`,
      });
    }
    prev = ok ? Number(r.balance) : expected;
  });
  const bad = checks.length;
  checks.push({
    id: 'running-balance',
    ok: bad === 0,
    message: bad === 0 ? `All ${rows.length} rows agree with the previous balance` : `${rows.length - bad} rows agree with the previous balance`,
  });
  return checks;
}

/** Minimal multipart/form-data parser: returns {fields, file:{name, data}}. */
function parseMultipart(buf, contentType) {
  const m = /boundary=(?:"([^"]+)"|([^;]+))/.exec(contentType ?? '');
  const out = { fields: {}, file: null };
  if (!m) return out;
  const delim = Buffer.from(`--${m[1] ?? m[2]}`);
  let pos = buf.indexOf(delim);
  while (pos !== -1) {
    const start = pos + delim.length;
    const next = buf.indexOf(delim, start);
    if (next === -1) break;
    const part = buf.subarray(start + 2, next - 2); // drop CRLF after boundary and before the next one
    const split = part.indexOf('\r\n\r\n');
    const head = part.subarray(0, split).toString('utf8');
    const body = part.subarray(split + 4);
    const name = /name="([^"]*)"/.exec(head)?.[1];
    const filename = /filename="([^"]*)"/.exec(head)?.[1];
    if (filename !== undefined) out.file = { name: filename, data: Buffer.from(body) };
    else if (name) out.fields[name] = body.toString('utf8');
    pos = next;
  }
  return out;
}

// Sample values for developing the plans screen only. They are not real prices: none are set (PRODUCT.md).
const SAMPLE_PLANS = { currency: 'INR', packs: [{ id: 'pack-s', pages: 100, price: 100 }, { id: 'pack-m', pages: 500, price: 400 }], annual: { price: 1000 } };
const ALL_SCREENS = ['upload', 'history', 'settings', 'templates', 'compare', 'plans'];

/** A job's rows as a ledger: signed amount (credit minus debit) per entry. */
const ledgerOf = (job) => {
  let rows = latest(job).rows.map((r) => ({ date: r.date, narration: r.narration, amount: (Number(r.credit) || 0) - (Number(r.debit) || 0) }));
  // Mock conventions: a name with "other" differs from the sample in all three ways; one with "may" is a May ledger.
  if (job.name.includes('other')) {
    rows = rows.slice(0, -1).map((r) => (r.narration === 'GST payment, CGST' ? { ...r, amount: -9540 } : r));
    rows.push({ date: '28 Apr', narration: 'Bank charges', amount: -118 });
  }
  return job.name.includes('may') ? rows.map((r) => ({ ...r, date: r.date.replace('Apr', 'May') })) : rows;
};
const latest = (job) => job.revisions[job.revisions.length - 1];

/** Matches by date and narration; the same entry with the same amount is matched, with another amount it differs. */
function compareLedgers(l1, l2) {
  const out = { matched: [], only_in_1: [], only_in_2: [], amount_differs: [] };
  const rest = [...l2];
  for (const a of l1) {
    const i = rest.findIndex((b) => b.date === a.date && b.narration === a.narration);
    if (i === -1) out.only_in_1.push(a);
    else {
      const [b] = rest.splice(i, 1);
      if (a.amount === b.amount) out.matched.push(a);
      else out.amount_differs.push({ date: a.date, narration: a.narration, amount_1: a.amount, amount_2: b.amount });
    }
  }
  out.only_in_2 = rest;
  const months = (l) => [...new Set(l.map((r) => r.date.split(' ')[1]))].sort().join();
  return { ...out, period_mismatch: months(l1) !== months(l2) };
}

const MIME = { pdf: 'application/pdf', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', csv: 'text/csv', md: 'text/markdown', txt: 'text/plain' };
const ext = (name) => name.split('.').pop().toLowerCase();

/** `screens` and `plans` are what public-config reports; pass `plans: null` for a service with no plan data. */
export function createMockCore({ origin, screens = ALL_SCREENS, plans = SAMPLE_PLANS, drive = false }) {
  const jobs = new Map(); // id -> job
  const parties = [];
  const templates = [];
  const settings = { keep_history: true };
  const driveStates = new Set(); // issued by /me/drive/connect, each good for one callback
  let driveConnected = false;
  const settingsOut = () => (drive ? { ...settings, drive_connected: driveConnected } : settings);
  let seq = 100;

  const send = (res, status, body, headers = {}) => {
    const isBuf = Buffer.isBuffer(body) || typeof body === 'string';
    res.writeHead(status, { 'Content-Type': isBuf ? 'application/octet-stream' : 'application/json', ...headers });
    res.end(isBuf ? body : JSON.stringify(body));
  };
  const fail = (res, status, code, message, retryable = false) => send(res, status, { code, message, retryable });

  const publicJob = ({ id, name, party_id, created, error, polls, revisions }) => {
    const done = polls >= 3 || Date.now() - created >= 3000;
    const status = error ? (done ? 'failed' : polls >= 2 ? 'running' : 'queued') : done ? 'done' : polls >= 2 ? 'running' : 'queued';
    return { id, status, name, party_id, created_at: new Date(created).toISOString(), edited_by_user: revisions.length > 1, ...(status === 'failed' && { error }) };
  };

  const resultOf = (job, rev) => {
    const r = job.revisions[rev - 1];
    return { revision: rev, edited_by_user: rev > 1, columns: COLUMNS, rows: r.rows, checks: runChecks(r.rows), details: r.details };
  };

  async function readBody(req) {
    const chunks = [];
    for await (const c of req) chunks.push(c);
    return Buffer.concat(chunks);
  }

  return createServer(async (req, res) => {
    try {
      const reqOrigin = req.headers.origin;
      if (reqOrigin) {
        if (reqOrigin !== origin) return fail(res, 403, 'forbidden_origin', 'Origin not allowed');
        res.setHeader('Access-Control-Allow-Origin', origin);
        res.setHeader('Vary', 'Origin');
        res.setHeader('Access-Control-Allow-Headers', 'Authorization, Content-Type');
        res.setHeader('Access-Control-Allow-Methods', 'GET, POST, PATCH, PUT, DELETE, OPTIONS');
      }
      if (req.method === 'OPTIONS') return send(res, 204, '');

      const url = new URL(req.url, 'http://mock');
      const path = url.pathname;
      const q = url.searchParams;

      if (req.method === 'GET' && path === '/public-config') {
        return send(res, 200, {
          brand: { name: 'LipiParse' },
          devLogin: true,
          documentTypes: ['bank_statement', 'invoice'],
          limits: { maxPages: 5, maxFileMb: 10 },
          trial: { scans: 10, pages: 5 }, // sample numbers, as a policy_demo service reports them
          screens,
          ...(plans && { plans }),
          ...(drive && { drive: true }),
        });
      }

      // Stands in for Google's consent page: sends the browser back to the settings page like Google does after consent.
      // (The frontend only navigates to accounts.google.com, so this is reached by hand, never by the Connect button.)
      if (drive && req.method === 'GET' && path === '/mock/drive/authorize') {
        const back = new URL('/workspace/settings/', origin);
        back.searchParams.set('code', 'mock-code');
        back.searchParams.set('state', q.get('state') ?? '');
        return send(res, 302, '', { Location: back.href });
      }

      if (req.headers.authorization !== `Bearer ${TOKEN}`) return fail(res, 401, 'unauthorized', 'Sign in to continue.');

      if (path === '/parties') {
        if (req.method === 'GET') return send(res, 200, parties);
        if (req.method === 'POST') {
          const { name } = JSON.parse((await readBody(req)).toString() || '{}');
          if (!name) return fail(res, 422, 'invalid', 'A party needs a name.');
          const party = { id: `p${parties.length + 1}`, name };
          parties.push(party);
          return send(res, 200, party);
        }
      }

      // Google Drive is off unless createMockCore({drive: true}) / --drive: then public-config says so and /me/drive/* works,
      // without Google: connect answers a local authorize_url, callback accepts any issued state once. Off: 404 not_available.
      if (path.startsWith('/me/drive')) {
        if (!drive) return fail(res, 404, 'not_available', 'Google Drive is not available on this service.');
        if (req.method === 'POST' && path === '/me/drive/connect') {
          const state = `mock-state-${++seq}`;
          driveStates.add(state);
          return send(res, 200, { authorize_url: `http://${req.headers.host}/mock/drive/authorize?state=${state}` });
        }
        if (req.method === 'POST' && path === '/me/drive/callback') {
          const { code, state } = JSON.parse((await readBody(req)).toString() || '{}');
          if (!code || !driveStates.delete(state)) return fail(res, 400, 'invalid_state', 'This connection link is no longer valid. Connect again.');
          driveConnected = true;
          return send(res, 200, { drive_connected: true });
        }
        if ((req.method === 'DELETE' && path === '/me/drive') || (req.method === 'POST' && path === '/me/drive/disconnect')) {
          const { delete_server_copies } = JSON.parse((await readBody(req)).toString() || '{}');
          driveConnected = false;
          const deleted_jobs = delete_server_copies === true ? jobs.size : 0;
          if (delete_server_copies === true) jobs.clear();
          return send(res, 200, { drive_connected: false, deleted_jobs });
        }
      }
      if (req.method === 'GET' && path === '/me/settings') return send(res, 200, settingsOut());
      if (req.method === 'PUT' && path === '/me/settings') {
        Object.assign(settings, JSON.parse((await readBody(req)).toString() || '{}'));
        return send(res, 200, settingsOut());
      }

      if (req.method === 'GET' && path === '/me/plan') return send(res, 200, { trial_pages_left: 6 });

      // Templates are scoped by party: GET /templates?party_id=p1 lists p1's; without party_id, those saved with no party.
      if (path === '/templates') {
        if (req.method === 'GET') return send(res, 200, templates.filter((t) => (t.party_id ?? null) === (q.get('party_id') ?? null)));
        if (req.method === 'POST') {
          const { name, party_id, mapping } = JSON.parse((await readBody(req)).toString() || '{}');
          if (!name || !mapping || typeof mapping !== 'object') return fail(res, 422, 'invalid', 'A template needs a name and a column mapping.');
          const template = { id: `t${templates.length + 1}`, name, party_id: party_id ?? null, mapping };
          templates.push(template);
          return send(res, 200, template);
        }
      }
      const tm = /^\/templates\/([^/]+)$/.exec(path);
      if (tm && req.method === 'DELETE') {
        const i = templates.findIndex((t) => t.id === tm[1]);
        if (i === -1) return fail(res, 404, 'not_found', 'No such template.');
        templates.splice(i, 1);
        return send(res, 204, '');
      }

      if (req.method === 'POST' && path === '/compare') {
        const { job_id_1, job_id_2 } = JSON.parse((await readBody(req)).toString() || '{}');
        if (job_id_1 === job_id_2) return fail(res, 422, 'invalid', 'Choose two different ledgers.');
        const pair = [job_id_1, job_id_2].map((id) => jobs.get(id));
        if (pair.some((j) => !j)) return fail(res, 404, 'not_found', 'No such job.');
        if (pair.some((j) => publicJob(j).status !== 'done')) return fail(res, 409, 'not_ready', 'A job has not finished.', true);
        return send(res, 200, compareLedgers(...pair.map(ledgerOf)));
      }

      if (req.method === 'GET' && path === '/search') {
        const needle = (q.get('q') ?? '').toLowerCase();
        const hits = [];
        if (needle) {
          for (const job of jobs.values()) {
            // A job whose name alone matches is a hit with row null, like the real core's name row.
            if (job.name.toLowerCase().includes(needle)) hits.push({ job_id: job.id, job_name: job.name, row: null, text: job.name });
            latest(job).rows.forEach((r, row) => {
              if (String(r.narration).toLowerCase().includes(needle)) hits.push({ job_id: job.id, job_name: job.name, row, text: r.narration });
            });
          }
        }
        return send(res, 200, hits);
      }

      if (path === '/jobs') {
        if (req.method === 'GET') {
          const list = [...jobs.values()].reverse().filter((j) => !q.get('party_id') || j.party_id === q.get('party_id'));
          return send(res, 200, list.map(publicJob));
        }
        if (req.method === 'POST') {
          const { fields, file } = parseMultipart(await readBody(req), req.headers['content-type']);
          if (!file) return fail(res, 422, 'invalid', 'No file in the upload.');
          if (file.name.includes('locked')) {
            if (!fields.password) return fail(res, 422, 'password_required', 'This PDF is locked. Enter its password.');
            if (fields.password !== 'secret') return fail(res, 422, 'password_wrong', 'That password did not open the PDF.');
          }
          // template_id is recorded, not applied. Same checks as the real core: the tenant's template, and a party template needs that party.
          const template = fields.template_id ? templates.find((t) => t.id === fields.template_id) : undefined;
          if (fields.template_id && !template) return fail(res, 404, 'not_found', 'No such template.');
          if (template?.party_id && template.party_id !== (fields.party_id || null)) {
            return fail(res, 422, 'template_party_mismatch', 'That template belongs to another party.');
          }
          const id = String(++seq);
          jobs.set(id, {
            id,
            name: file.name,
            file,
            party_id: fields.party_id || undefined,
            template_id: template?.id,
            created: Date.now(),
            polls: 0,
            error: file.name.includes('fail') ? { code: 'ocr_failed', message: 'The text could not be read from this file.' } : undefined,
            revisions: [{ rows: sampleRows(), details: DETAILS }],
          });
          return send(res, 200, publicJob(jobs.get(id)));
        }
      }

      const m = /^\/jobs\/([^/]+)(?:\/(file|result|export))?$/.exec(path);
      if (m) {
        const job = jobs.get(m[1]);
        if (!job) return fail(res, 404, 'not_found', 'No such job.');
        const [, , sub] = m;

        if (!sub && req.method === 'GET') {
          job.polls += 1;
          return send(res, 200, publicJob(job));
        }
        if (!sub && req.method === 'DELETE') {
          jobs.delete(job.id);
          return send(res, 204, '');
        }
        if (sub === 'file' && req.method === 'GET') {
          return send(res, 200, job.file.data, {
            'Content-Type': MIME[ext(job.name)] ?? 'application/octet-stream',
            'Content-Disposition': `attachment; filename="${encodeURIComponent(job.name)}"`,
          });
        }
        if (sub && publicJob(job).status !== 'done') return fail(res, 409, 'not_ready', 'The job has not finished.', true);

        if (sub === 'result' && req.method === 'GET') {
          const rev = Number(q.get('revision')) || job.revisions.length;
          if (!job.revisions[rev - 1]) return fail(res, 404, 'not_found', 'No such revision.');
          return send(res, 200, resultOf(job, rev));
        }
        if (sub === 'result' && req.method === 'PATCH') {
          const { base_revision, rows, details } = JSON.parse((await readBody(req)).toString() || '{}');
          if (base_revision !== job.revisions.length) {
            return fail(res, 409, 'stale_revision', 'Someone else saved a newer revision. Reload to see it.');
          }
          job.revisions.push({ rows, details: Array.isArray(details) ? details : latest(job).details }); // no details: keep the stored ones
          return send(res, 200, resultOf(job, job.revisions.length));
        }
        if (sub === 'export' && req.method === 'GET') {
          const format = q.get('format') ?? 'csv';
          const rows = latest(job).rows;
          const cells = (r) => COLUMNS.map((c) => r[c.field] ?? '');
          const stem = job.name.replace(/\.[^.]+$/, '');
          if (format === 'md') {
            const md = [COLUMNS.map((c) => c.header), COLUMNS.map(() => '---'), ...rows.map(cells)].map((r) => `| ${r.join(' | ')} |`).join('\n');
            return send(res, 200, md, { 'Content-Type': 'text/markdown; charset=utf-8', 'Content-Disposition': `attachment; filename="${stem}.md"` });
          }
          const csv = [COLUMNS.map((c) => c.header), ...rows.map(cells)].map((r) => r.map((v) => `"${String(v).replaceAll('"', '""')}"`).join(',')).join('\n');
          // ponytail: xlsx is CSV bytes under the xlsx content type; the mock does not build a real workbook.
          const xlsx = format === 'xlsx';
          return send(res, 200, csv, {
            'Content-Type': xlsx ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' : 'text/csv; charset=utf-8',
            'Content-Disposition': `attachment; filename="${stem}.${xlsx ? 'xlsx' : 'csv'}"`,
          });
        }
      }

      return fail(res, 404, 'not_found', 'No such endpoint.');
    } catch (e) {
      return fail(res, 500, 'internal', String(e.message ?? e), true);
    }
  });
}

// CLI entry: node mock-core/server.mjs --port 8000 --origin http://localhost:3000
if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const arg = (name, dflt) => {
    const i = process.argv.indexOf(`--${name}`);
    return i === -1 ? dflt : process.argv[i + 1];
  };
  const port = Number(arg('port', '8000'));
  const origin = arg('origin', 'http://localhost:3000');
  const screens = arg('screens', '') ? arg('screens', '').split(',') : undefined; // e.g. --screens upload,history
  const plans = arg('plans', '') === 'none' ? null : undefined; // --plans none: public-config has no plans
  const drive = process.argv.includes('--drive'); // --drive: public-config says drive: true and /me/drive/* works
  createMockCore({ origin, screens, plans, drive }).listen(port, () => console.log(`mock core on http://localhost:${port}, CORS origin ${origin}, token ${TOKEN}`));
}
