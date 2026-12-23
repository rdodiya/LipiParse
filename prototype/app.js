// LipiParse prototype. No backend: every name, figure and document here is sample data.
// Hash routes mirror the real app's paths (#/workspace/history = /workspace/history/). ?state=... shows special states.
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const inr = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = (v) => (v === null || v === undefined || v === '' ? '' : inr.format(v));
  const lang = (s) => (/[\u0A80-\u0AFF]/.test(s) ? 'gu' : /[\u0900-\u097F]/.test(s) ? 'hi' : 'en');
  const reduce = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const icon = (n, c = '') => `<svg class="i ${c}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
  const mark = (k) => `<span class="mk mk-${k}" aria-hidden="true">${icon(k === 'ok' ? 'tick' : 'cross')}</span>`;
  const stateMark = (ok) => `<span class="mk-swap" data-ok="${ok}">${mark('ok')}${mark('fail')}<span class="sr-only">${ok ? 'Agrees' : 'Needs review'}</span></span>`;
  const clone = (r) => r.map((x) => ({ ...x }));
  const store = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* storage blocked: this visit only */ } };
  const read = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };

  /* ================= Signed-in user ================= */
  // Stands in for the `email` and `picture` claims of the Google ID token. The picture is an inline SVG (the prototype loads no
  // external images). With no picture, or one that fails to load, the initial shows instead.
  const USER = {
    email: 'asha@example.com',
    picture: "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' fill='%23d9a273'/%3E%3Ccircle cx='32' cy='26' r='11' fill='%23f3d2b3'/%3E%3Cpath d='M9 64c2-15 12-23 23-23s21 8 23 23z' fill='%233b6ea5'/%3E%3C/svg%3E",
  };
  const avatar = (u = USER, c = '') => `<span class="avatar ${c}" aria-hidden="true">${esc(u.email[0].toUpperCase())}${u.picture ? `<img src="${esc(u.picture)}" alt="" onerror="this.remove()">` : ''}</span>`;
  const who = (u = USER) => `${avatar(u)}<span>${esc(u.email)}</span>`;

  /* ================= Sample data ================= */
  const PARTIES = [{ id: 'p1', name: 'Patel & Co' }, { id: 'p2', name: 'Mehta Textiles' }, { id: 'p3', name: 'Shah Brothers' }];
  const partyName = (id) => PARTIES.find((p) => p.id === id)?.name;
  const OPENING = 124500;
  // What the original says. OCR misreads row 7's balance as 2,13,630.00.
  const TRUTH = [
    { d: '02 Apr', n: 'UPI / Sharma Traders', dr: 12000, cr: null, b: 112500 },
    { d: '03 Apr', n: 'NEFT / ગ્રાહક ચુકવણી, Patel & Co', dr: null, cr: 45000, b: 157500 },
    { d: '05 Apr', n: 'ભાડું, દુકાન નં. 4', dr: 18000, cr: null, b: 139500 },
    { d: '08 Apr', n: 'GST payment, CGST', dr: 9450, cr: null, b: 130050 },
    { d: '09 Apr', n: 'IMPS / मेहता टेक्सटाइल्स', dr: null, cr: 27300, b: 157350 },
    { d: '12 Apr', n: 'વીજળી બિલ', dr: 3820, cr: null, b: 153530 },
    { d: '15 Apr', n: 'NEFT / Shah Brothers', dr: null, cr: 60000, b: 213530 },
    { d: '18 Apr', n: 'ચેક ક્લિયરિંગ 004512', dr: 15000, cr: null, b: 198530 },
    { d: '21 Apr', n: 'UPI / Chai Point', dr: 240, cr: null, b: 198290 },
    { d: '25 Apr', n: 'કર્મચારી પગાર', dr: 42000, cr: null, b: 156290 },
  ];
  const OCR = clone(TRUTH); OCR[6].b = 213630;
  const COLS = [['d', 'Date'], ['n', 'Narration'], ['dr', 'Debit'], ['cr', 'Credit'], ['b', 'Balance']];
  const NUMERIC = new Set(['dr', 'cr', 'b']);
  let JOBS = [
    { id: 'j1', name: 'Sample bank statement, April 2026.pdf', party: 'p1', date: '19 Dec 2026', status: 'done', drive: null, edited: false },
    { id: 'j2', name: 'Cash credit ledger, Q2.pdf', party: 'p2', date: '17 Dec 2026', status: 'done', drive: 'done', edited: true },
    { id: 'j3', name: 'Purchase invoice 1182.jpg', party: 'p3', date: '14 Dec 2026', status: 'done', drive: 'pending', edited: false },
    { id: 'j4', name: 'ભાડા કરાર.pdf', party: 'p1', date: '09 Dec 2026', status: 'failed', drive: null, edited: false },
    { id: 'j5', name: 'Statement March 2026.pdf', party: 'p2', date: '02 Dec 2026', status: 'done', drive: 'failed', edited: false },
    { id: 'j6', name: 'Holdings summary.pdf', party: null, date: '21 Nov 2026', status: 'running', drive: null, edited: false },
  ];
  let TEMPLATES = [
    { id: 't1', name: 'Monthly statement', party: 'p1', cols: ['Date', 'Narration', 'Debit', 'Credit', 'Balance'] },
    { id: 't2', name: 'Cash credit ledger', party: 'p2', cols: ['Date', 'Particulars', 'Debit', 'Credit', 'Balance'] },
    { id: 't3', name: 'Two-column ledger', party: null, cols: ['Date', 'Particulars', 'Amount'] },
  ];
  const CMP = {
    matched: [['02 Apr', 'UPI / Sharma Traders', 12000], ['09 Apr', 'IMPS / मेहता टेक्सटाइल्स', 27300], ['15 Apr', 'NEFT / Shah Brothers', 60000], ['25 Apr', 'કર્મચારી પગાર', 42000]],
    only1: [['21 Apr', 'UPI / Chai Point', 240]],
    only2: [['28 Apr', 'Credit note 0042', 5600]],
    differs: [['05 Apr', 'ભાડું, દુકાન નં. 4', 18000, 18500]],
  };
  const STATUS = { queued: 'Waiting in queue', running: 'Reading the document', done: 'Done', failed: 'Failed' };
  const LIMITS = { mb: 10, pages: 3, scans: 2 };

  /* ================= Job editor state ================= */
  const S = { rows: clone(OCR), saved: clone(OCR), revs: [{ n: 1, label: 'Original OCR output' }], dirty: false, sel: null, filter: '', mode: read('lp-job-view') === 'editor' ? 'editor' : 'split', hasJob: true };
  const settings = { keep: true, drive: 'none', note: null, wipe: false };

  function runChecks(rows) {
    let prev = OPENING;
    return rows.map((r) => {
      const expected = Math.round((prev - (r.dr || 0) + (r.cr || 0)) * 100) / 100;
      const ok = Math.abs((r.b || 0) - expected) < 0.005;
      prev = ok ? r.b : expected;
      return { ok, expected };
    });
  }
  function parseMoney(t) {
    const s = t.replace(/[,\s₹]/g, '');
    if (s === '') return null;
    return /^-?\d+(\.\d{1,2})?$/.test(s) ? Number(s) : NaN;
  }

  /* ================= Shared bits ================= */
  let tt;
  function toast(m, kind) {
    const t = $('#toast');
    t.innerHTML = (kind ? mark(kind) : '') + `<span>${esc(m)}</span>`;
    t.classList.add('on'); clearTimeout(tt); tt = setTimeout(() => t.classList.remove('on'), 2800);
  }
  function dialog(html, bind) {
    const d = $('#dialog');
    d.innerHTML = html; d.showModal();
    $$('[data-close]', d).forEach((b) => b.addEventListener('click', () => d.close()));
    bind?.(d);
    return d;
  }
  const head = (title, sub = '', right = '') => `<div class="page-head"><div><h1>${title}</h1>${sub ? `<p>${sub}</p>` : ''}</div>${right}</div>`;
  const empty = (ic, title, text, action = '') => `<div class="empty"><span class="empty-icon">${icon(ic)}</span><p class="strong">${title}</p><p>${text}</p>${action}</div>`;
  const failBox = (text, retry = 'Try again') => `<div class="empty" role="alert"><span class="empty-icon">${mark('fail')}</span><p>${text}</p><button type="button" class="btn" data-act="toast" data-msg="Prototype: nothing to retry">${retry}</button></div>`;
  const partyOptions = (sel, none = 'No party') => `<option value="">${none}</option>` + PARTIES.map((p) => `<option value="${p.id}"${p.id === sel ? ' selected' : ''}>${esc(p.name)}</option>`).join('');
  const jobHref = (id) => `#/workspace/job?id=${id}`;
  const statusCell = (s) => `${s === 'done' ? mark('ok') : s === 'failed' ? mark('fail') : s === 'queued' ? icon('clock', 'muted') + ' ' : ''}${STATUS[s]}`;
  const skeletonRows = (n, cols) => Array.from({ length: n }, () => `<tr>${Array.from({ length: cols }, (_, i) => `<td><span class="skeleton" style="width:${[70, 45, 55, 40][i % 4]}%"></span></td>`).join('')}</tr>`).join('');
  const unavailable = () => `<div class="card state-page" style="min-height:auto"><div class="inner"><span class="empty-icon" style="width:44px;height:44px;border-radius:50%;display:grid;place-items:center;background:var(--muted)">${icon('cloud-off')}</span><h1 style="font-size:1.25rem">Not available</h1><p>This screen is not available on this service.</p><a class="btn" href="#/workspace">Upload</a></div></div>`;

  /* ================= Public pages ================= */
  const DEMO_ROWS = [5, 6, 7];
  function home() {
    return `<div class="wrap">
      <section class="hero">
        <div>
          <h1>PDFs and scans in. <em>Checked</em> Excel out.</h1>
          <p class="lead">LipiParse reads Gujarati, Hindi and English documents, checks every row against its own totals, and lets you fix mistakes before you export.</p>
          <div class="cta-row">
            <a class="btn btn-primary btn-lg" href="#/workspace">${icon('upload')}Upload a file</a>
            <a class="btn btn-lg" href="#/login">See a sample</a>
          </div>
          <p class="hero-note">Sign in with Google to start.</p>
          <ul class="legend" aria-label="Check marks"><li>${mark('ok')}Agrees with the original</li><li>${mark('fail')}Differs, needs review</li></ul>
        </div>
        <div class="card demo" aria-label="Live sample">
          <div class="demo-bar"><span class="dots" aria-hidden="true"><span></span><span></span><span></span></span><span class="strong small grow">Sample bank statement</span><span class="badge badge-outline">Sample data</span></div>
          <div class="demo-body">
            <div><p class="small muted" style="margin-bottom:6px">Original, row 7</p>
              <div class="doc" style="max-height:none;padding:10px 12px"><div class="doc-line" style="border:0"><span>15 Apr</span><span>NEFT / Shah Brothers</span><span></span><span class="num">60,000.00</span><span class="num">2,13,530.00</span></div></div>
            </div>
            <div class="card table-wrap" style="box-shadow:none"><table class="grid" aria-label="Sample extracted rows" id="demo-grid"></table></div>
          </div>
          <div class="demo-foot"><p role="status" id="demo-status" class="grow"></p><button type="button" class="btn btn-ghost btn-sm" data-act="replay">Replay</button></div>
        </div>
      </section>
      <section class="band" aria-labelledby="how">
        <div class="band-head"><h2 id="how">How a job runs</h2><p>Four steps, and nothing is exported until you have seen it.</p></div>
        <ol class="steps">
          <li class="card"><h3>Upload</h3><p>A PDF, scan or phone photo. Locked PDFs ask for the password once and never store it.</p></li>
          <li class="card"><h3>Preview</h3><p>Your original sits on the left, the extracted rows on the right.</p></li>
          <li class="card"><h3>Edit and search</h3><p>Fix any cell. The original is never overwritten: your changes are saved as a new revision.</p></li>
          <li class="card"><h3>Export</h3><p>Excel, CSV or Markdown, from the latest revision.</p></li>
        </ol>
      </section>
      <section class="band" aria-labelledby="checked">
        <div class="band-head"><h2 id="checked">What gets checked</h2></div>
        <div class="card table-wrap"><table class="table" aria-label="Checks by document type">
          <thead><tr><th>Document</th><th>Check</th><th>Status</th></tr></thead>
          <tbody>
            <tr><td class="strong">Bank statement</td><td>Each balance equals the previous balance plus credits minus debits</td><td><span class="badge">First release</span></td></tr>
            <tr><td class="strong">GST invoice</td><td>GSTIN format and check digit. Totals equal line items plus tax</td><td><span class="badge badge-outline">Planned</span></td></tr>
            <tr><td class="strong">Investment statement</td><td>Quantity times price equals value. Totals add up</td><td><span class="badge badge-outline">Planned</span></td></tr>
          </tbody></table></div>
      </section>
      <section class="band" aria-labelledby="scripts">
        <div class="band-head"><h2 id="scripts">Your script, read as written</h2><p>Gujarati and Hindi narrations stay in their own script in the grid and in the Excel file.</p></div>
        <div class="scripts" aria-label="Same word in three scripts">
          <div class="card"><p class="word" lang="gu">ભાડું</p><p class="cap">Gujarati</p></div>
          <div class="card"><p class="word" lang="hi">किराया</p><p class="cap">Hindi</p></div>
          <div class="card"><p class="word" lang="en">Rent</p><p class="cap">English</p></div>
        </div>
      </section>
      <section class="band" aria-labelledby="live">
        <div class="band-head"><h2 id="live">Where your files live</h2><p><a class="link" href="#/privacy">Read the privacy notes</a></p></div>
        <div class="facts">
          <div class="card"><p class="big">30 days</p><p>Files are kept on our server, then deleted.</p></div>
          <div class="card"><p class="big">Files encrypted</p><p>Every stored file is locked with strong encryption. Your Google Drive connection is encrypted too.</p></div>
          <div class="card"><p class="big">7-day grace</p><p>Switch history off and your files are deleted after 7 days.</p></div>
          <div class="card"><p class="big mono" style="font-size:1.25rem">LipiParse/</p><p>Or save results to this folder in your own Google Drive.</p></div>
        </div>
      </section>
      <section class="band closing" aria-labelledby="try">
        <h2 id="try">Try it on one statement</h2>
        <a class="btn btn-primary btn-lg" href="#/workspace">${icon('upload')}Upload a file</a>
      </section>
    </div>`;
  }
  let demoTimer;
  function mountHome() {
    let fixed = false;
    const draw = () => {
      const rows = DEMO_ROWS.map((i) => ({ ...TRUTH[i], b: i === 6 && !fixed ? 213630 : TRUTH[i].b }));
      const all = clone(TRUTH); all[6].b = rows[1].b;
      const res = runChecks(all);
      const grid = $('#demo-grid'), status = $('#demo-status');
      if (!grid) return;
      if (!grid.rows.length) {
        grid.innerHTML = `<thead><tr><th class="c-mk"><span class="sr-only">Check</span></th><th class="c-n">#</th><th>Date</th><th>Narration</th><th class="num">Debit</th><th class="num">Credit</th><th class="num">Balance</th></tr></thead><tbody>${rows.map((r, k) =>
          `<tr><td class="c-mk"></td><td class="c-n">${DEMO_ROWS[k] + 1}</td><td class="ro">${r.d}</td><td class="ro" lang="${lang(r.n)}">${esc(r.n)}</td><td class="ro num">${money(r.dr)}</td><td class="ro num">${money(r.cr)}</td><td class="ro num" data-b></td></tr>`).join('')}</tbody>`;
        $$('tbody tr', grid).forEach((tr) => { tr.cells[0].innerHTML = stateMark(true); });
      }
      $$('tbody tr', grid).forEach((tr, k) => {
        const ok = res[DEMO_ROWS[k]].ok;
        tr.classList.toggle('is-fail', !ok);
        $('.mk-swap', tr).dataset.ok = ok;
        $('.sr-only', tr).textContent = ok ? 'Agrees' : 'Needs review';
        const b = $('[data-b]', tr); b.textContent = money(rows[k].b); b.classList.toggle('cell-fail', !ok);
      });
      status.innerHTML = `<span class="status-line st fade ${fixed ? 'st-ok' : 'st-fail'}">${fixed ? `${mark('ok')}Row 7 now agrees with the original.` : `${mark('fail')}Row 7: read 2,13,630.00. The original says 2,13,530.00.`}</span>`;
    };
    const play = (first) => {
      clearTimeout(demoTimer); fixed = first && reduce(); draw();
      if (!fixed) demoTimer = setTimeout(() => { fixed = true; draw(); }, 600);
    };
    ACT.replay = () => play(false);
    play(true);
  }

  const CONTENT = {
    'bank-statements': { t: 'Bank statements to checked Excel', d: 'Upload a bank statement as a PDF, scan or phone photo. LipiParse reads the rows and checks that every balance equals the previous balance plus credits minus debits.', cta: ['Upload a file', '#/workspace'], badge: 'First release',
      body: `<h2>What you give it</h2><ul><li><strong>Input.</strong> Digital PDF, scanned PDF, JPG or PNG. Locked PDFs ask for the password once and never store it.</li><li><strong>Languages.</strong> English, Gujarati and Hindi narrations stay in their own script.</li></ul>
      <h2>What you get back</h2><ul><li><strong>Columns.</strong> Date, narration, debit, credit, balance.</li><li><strong>Check.</strong> The running balance, row by row. The row that does not agree is named, and the cell is ringed.</li><li><strong>Output.</strong> Excel (.xlsx), CSV or Markdown, from the latest revision.</li></ul>
      <h2>Where this stands</h2><p>Table extraction is in the first release. The balance check comes with the bank statement module.</p><p>For the steps, see <a class="link" href="#/how-to/bank-statement-to-excel">how to convert a bank statement to Excel</a>.</p>` },
    invoices: { t: 'GST invoices to checked Excel', d: 'Vendor, GSTIN, invoice number, date, line items, tax and total from an invoice PDF or photo, each checked before export. Planned after the first release.', badge: 'Planned',
      body: `<h2>Planned fields and checks</h2><ul><li><strong>Input.</strong> Digital PDF, scanned PDF or photo.</li><li><strong>Fields.</strong> Vendor, GSTIN, invoice number, date, line items, tax, total.</li><li><strong>Check.</strong> GSTIN format and check digit. Totals equal line items plus tax.</li><li><strong>Output.</strong> Excel (.xlsx) or CSV. Tally import files may follow later.</li></ul>
      <h2>Where this stands</h2><p>Invoice checks are planned after the first release and are not running yet.</p><p>Want to try the first release on a document? <a class="link" href="#/workspace">Upload a file</a>.</p>` },
    'audit-ledger': { t: 'Audit ledger compare', d: 'Compare your ledger with the other party’s. Entries are matched by date and amount and sorted into four lists. Planned.', badge: 'Planned',
      body: `<h2>How it will work</h2><ul><li><strong>Input.</strong> Two ledger PDFs.</li><li><strong>Result.</strong> Matched. Only in ledger 1. Only in ledger 2. Amount differs.</li><li><strong>Safety.</strong> A warning appears when the two ledgers cover different periods.</li></ul><h2>Where this stands</h2><p>Ledger compare is planned and is not available yet.</p>` },
    pricing: { t: 'Pricing', d: 'Plans and prices are not set yet. There is a free trial, capped by pages. Page packs and an annual plan come later.', cta: ['Start the free trial', '#/login'],
      body: `<h2>Plans and prices are not set yet</h2><p>We have not decided what LipiParse will cost, so no prices are shown here. This is what is planned.</p><ul><li><strong>Free trial.</strong> Capped by pages. Sign in with Google to use it.</li><li><strong>Page packs.</strong> Buy pages and use them any time. Planned, for after the first subscribers.</li><li><strong>Annual plan.</strong> Planned, for after the first subscribers.</li><li><strong>Firms.</strong> A firm workspace with its own parties and history is planned.</li></ul>` },
    privacy: { t: 'Privacy', d: 'What LipiParse does with your files, in plain words. Files are kept for 30 days. Every stored file is protected with strong encryption.',
      body: `<h2>How long files are kept</h2><p>Files, extracted results and search data are kept for 30 days, then deleted.</p><h2>Encryption</h2><p>Every stored file is protected with strong encryption. Google Drive tokens are encrypted.</p><h2>Turning history off</h2><p>Switch history off in Settings and your data is deleted after 7 days. Switch it on again within those 7 days to cancel the deletion.</p><h2>Your own Google Drive</h2><p>You can save originals and results to a <code>LipiParse/</code> folder in your Google Drive.</p><h2>Logs</h2><p>Logs record who did something and when. They never contain document content.</p><h2>Passwords on locked PDFs</h2><p>A password you type for a locked PDF is used to open that file once. It is never stored.</p><h2>Delete a job now</h2><p>Open <a class="link" href="#/workspace/history">History</a> and delete any job at once. You do not have to wait for the 30 days.</p>` },
    'convert/pdf-to-excel': { t: 'Convert PDF to Excel', d: 'Turn a PDF or a scan into an Excel file you have checked against the original. Edit any cell, then export to Excel, CSV or Markdown.', cta: ['Upload a file', '#/workspace'],
      body: `<h2>Checked, not guessed</h2><p>Most converters hand you a spreadsheet and ask you to trust it. LipiParse shows the original beside the extracted rows, so you can see where each value came from. Rows that fail a check are marked and named.</p>
      <h2>What it takes</h2><ul><li><strong>Input.</strong> Digital PDF, scanned PDF, JPG or PNG. Locked PDFs ask for the password once and never store it.</li><li><strong>Preview.</strong> The original on one side, the extracted table on the other. Select a row to find its line in the original.</li><li><strong>Edit.</strong> Fix any cell. The original OCR output is never overwritten: your changes are saved as a new revision, and you can restore the original.</li><li><strong>Output.</strong> Excel (.xlsx), CSV or Markdown, from the latest revision.</li></ul>
      <h2>Languages</h2><p>Gujarati, Hindi and English text stays in its own script in the grid and in the Excel file.</p><h2>Related</h2><p>Bank statements get a running-balance check: see <a class="link" href="#/bank-statements">bank statements to Excel</a>. Your files are kept for 30 days: see <a class="link" href="#/privacy">privacy</a>.</p>` },
    'how-to/bank-statement-to-excel': { t: 'How to convert a bank statement to Excel', d: 'Four steps from a bank statement PDF, scan or phone photo to a checked Excel file, with the failing row named if a balance does not add up.', cta: ['Upload a file', '#/workspace'],
      body: `<h2>Steps</h2><ol><li><strong>Upload.</strong> Sign in with Google, choose the party the statement belongs to, and drop in the PDF, scan or photo. If the PDF is locked, LipiParse asks for the password once and does not store it.</li><li><strong>Preview.</strong> Your original sits on the left and the extracted rows on the right. Select a row to see its line in the original.</li><li><strong>Check and edit.</strong> Each balance should equal the previous balance, minus the debit, plus the credit. A row that does not is marked and named, for example “Row 7: balance does not match”, with the numbers behind it. Correct the cell and the check clears.</li><li><strong>Export.</strong> Download Excel (.xlsx), CSV or Markdown from the latest revision.</li></ol>
      <h2>If something looks wrong</h2><p>Your changes are saved as a new revision called “Edited by you”. The original OCR output is revision 1 and is never overwritten, so you can restore it at any time.</p>
      <h2>Good to know</h2><ul><li>Narrations in Gujarati and Hindi stay in their own script.</li><li>Files are kept for 30 days. See <a class="link" href="#/privacy">privacy</a>.</li><li>Table extraction is in the first release; the balance check comes with the bank statement module. See <a class="link" href="#/bank-statements">bank statements</a>.</li></ol>` },
  };
  function content(key) {
    const p = CONTENT[key];
    const related = [['#/bank-statements', 'Bank statements'], ['#/how-to/bank-statement-to-excel', 'How to convert a bank statement'], ['#/convert/pdf-to-excel', 'Convert PDF to Excel'], ['#/privacy', 'Privacy']].filter(([h]) => h !== '#/' + key);
    return `<div class="wrap content">
      <header class="content-head">${p.badge ? `<span class="badge ${p.badge === 'Planned' ? 'badge-outline' : ''} status-pill">${p.badge}</span>` : ''}<h1>${p.t}</h1><p class="lead">${p.d}</p>
        ${p.cta ? `<div class="cta-row" style="margin-top:22px"><a class="btn btn-primary btn-lg" href="${p.cta[1]}">${p.cta[1] === '#/workspace' ? icon('upload') : ''}${p.cta[0]}</a></div>` : ''}</header>
      <article class="card prose">${p.body}</article>
      <aside class="aside card"><div class="card-header"><p class="card-title">Related</p></div><div class="card-content"><ul style="list-style:none;padding:0;display:grid;gap:8px">${related.map(([h, l]) => `<li><a class="link" href="${h}">${l}</a></li>`).join('')}</ul></div>
        <div class="card-footer"><p class="small muted">Files are kept for 30 days. Every stored file is encrypted.</p></div></aside>
    </div>`;
  }

  function login(q) {
    const st = q.get('state');
    const g = `<svg viewBox="0 0 18 18" aria-hidden="true"><path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 01-1.8 2.72v2.26h2.92A8.78 8.78 0 0017.64 9.2z"/><path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.84.86-3.04.86-2.34 0-4.32-1.58-5.03-3.7H.96v2.33A9 9 0 009 18z"/><path fill="#FBBC05" d="M3.97 10.72a5.4 5.4 0 010-3.44V4.95H.96a9 9 0 000 8.1z"/><path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.58A9 9 0 00.96 4.95l3.01 2.33C4.68 5.16 6.66 3.58 9 3.58z"/></svg>`;
    const body = st === 'unconfigured'
      ? `<p class="muted">Sign-in is not set up on this server yet.</p>`
      : `<p class="muted">The free trial includes ${LIMITS.scans} scans of up to ${LIMITS.pages} pages each.</p>
         <a class="btn btn-lg gbtn" href="#/workspace">${g}Continue with Google</a>
         ${st === 'gsi-failed' ? `<p role="alert" class="msg-fail">${mark('fail')}Google sign-in could not be loaded. Check your connection and reload the page.</p>` : '<p class="small muted">Prototype: this button goes straight to the workspace.</p>'}`;
    return `<div class="auth"><div style="display:grid;justify-items:center">
      <div class="card auth-card"><div class="card-header" style="flex-direction:column;align-items:center;text-align:center;padding-top:28px"><svg class="logo" style="width:40px;height:40px;margin-bottom:8px" aria-hidden="true"><use href="#i-logo"/></svg><h1 style="font-size:1.375rem">Sign in</h1><p class="card-description" style="font-size:.875rem">Use your Google account.</p></div>
        <div class="card-content" style="padding:20px 28px 28px">${body}</div></div>
      <div class="keep">${icon('lock')}<p><span class="strong" style="color:var(--foreground)">What we keep.</span> Your Google email, and the files and results of your jobs for 30 days. You can delete any job at once from History.</p></div>
    </div></div>`;
  }

  const statePage = (code, title, text, action) => `<div class="state-page"><div class="inner"><p class="code">${code}</p><h1>${title}</h1><p>${text}</p>${action}</div></div>`;
  const notFound = () => statePage('404', 'Page not found', 'That address does not exist. Go back to the start page.', '<a class="btn" href="#/">Back to LipiParse</a>');
  const down = () => `<div role="alert">${statePage(`<span class="empty-icon" style="width:44px;height:44px;border-radius:50%;display:grid;place-items:center;background:var(--muted);margin:auto">${icon('cloud-off')}</span>`, 'Service unreachable', 'LipiParse could not reach its server. Your files are safe. Check your internet connection, then try again. If it keeps failing, the service may be down for a short time.', '<button type="button" class="btn btn-primary" data-act="toast" data-msg="Prototype: still unreachable">Retry</button>')}</div>`;

  /* ================= Workspace: upload ================= */
  function jobStatus(st, name = 'Statement April 2026.pdf') {
    const body = {
      queued: `<p class="status-line muted">${icon('clock')}&nbsp;${STATUS.queued}</p>`,
      running: `<p class="status-line">${STATUS.running}</p><div class="progress indeterminate" aria-hidden="true"><div class="progress-bar"></div></div>`,
      done: `<p class="status-line">${mark('ok')}Done. ${esc(name)} has been read.&nbsp;<a class="link" href="${jobHref('j1')}">Open the result</a></p>`,
      failed: `<p class="status-line">${mark('fail')}The file could not be read. Check the file, then upload it again or choose another.</p>`,
      checking: `<p class="muted">Checking the job</p>`,
    }[st];
    return `<section class="card" aria-label="Upload status"><div class="card-content status-card"><div class="file-row"><span class="file-ico">${icon('file')}</span><div class="grow" style="min-width:0"><p class="strong small" style="overflow-wrap:anywhere" lang="${lang(name)}">${esc(name)}</p><p class="small muted">${st === 'done' ? 'Ready to review' : st === 'failed' ? 'Failed' : 'Party: Patel & Co'}</p></div>${st === 'done' ? '<span class="badge">Done</span>' : ''}</div><div role="status">${body}</div></div></section>`;
  }
  function pwPrompt(name, wrong) {
    return `<form class="pw" id="pw" aria-labelledby="pw-t">
      <div class="file-row"><span class="file-ico">${icon('lock')}</span><div><p id="pw-t" class="strong small">${esc(name)}</p>
      <p role="${wrong ? 'alert' : 'status'}" class="${wrong ? 'msg-fail' : 'small muted'}">${wrong ? mark('fail') + 'That password did not open the PDF. Check it and try again.' : 'This PDF is locked. Enter its password.'}</p></div></div>
      <div class="field"><label class="label" for="pw-in">PDF password</label><input class="input" id="pw-in" type="password" autocomplete="off"></div>
      <p class="small muted">It is used once to open this file and is never saved. Prototype: type “wrong” to see the wrong-password message.</p>
      <div class="row"><button type="submit" class="btn btn-primary">${icon('lock')}Unlock and upload</button><button type="button" class="btn btn-ghost" data-act="pw-cancel">Cancel</button></div>
    </form>`;
  }
  const uploadMsg = {
    toolarge: `Ledger 2025-26, all pages.pdf is 14.2 MB. The limit is ${LIMITS.mb} MB. Choose a smaller file, or split the document and upload the parts.`,
    type: 'Notes.docx is not a type LipiParse can read. Choose a PDF, JPG, PNG or TIFF file.',
    many: 'Upload one file at a time. Choose the file you want to read first.',
    emptyfile: 'Scan 0001.pdf is empty. Choose a file that has pages in it.',
    trial: 'Your free trial pages are used up.',
  };
  function recentTable(st) {
    if (st === 'new' || st === 'empty') return `<div class="card">${empty('history', 'No jobs yet', 'Upload a file above and it will appear here.')}</div>`;
    if (st === 'recenterror') return `<div class="card">${failBox('Recent jobs could not be loaded. The service did not answer.')}</div>`;
    return `<div class="card table-wrap"><table class="table hover"><thead><tr><th>File</th><th>Date</th><th>Status</th></tr></thead><tbody>${JOBS.slice(0, 5).map((j) =>
      `<tr><td><a href="${jobHref(j.id)}" lang="${lang(j.name)}">${esc(j.name)}</a></td><td class="tnum">${j.date}</td><td>${statusCell(j.status)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  function upload(q) {
    const st = q.get('state') || '';
    S.hasJob = st !== 'new';
    const msg = uploadMsg[st];
    return `${head('Upload', 'One file at a time. PDF, JPG, PNG or TIFF, up to ' + LIMITS.mb + ' MB and ' + LIMITS.pages + ' pages.')}
      <div class="up-grid">
        <section class="card" style="grid-area:pick" aria-labelledby="pick-h">
          <div class="card-header"><div><h2 class="card-title" id="pick-h">Job details</h2><p class="card-description">Both are optional.</p></div></div>
          <div class="card-content stack">
            <div class="field"><label class="label" for="party">Party</label><select class="select" id="party"${st === 'partyerror' ? ' disabled' : ''}>${partyOptions('p1')}</select></div>
            ${st === 'partyerror' ? `<p class="msg-fail">${mark('fail')}<span>Parties could not be loaded. Carry on without one, or <button type="button" class="btn btn-link" data-act="toast" data-msg="Prototype: nothing to retry">try again</button>.</span></p>` : ''}
            <div id="party-new">${st === 'newparty' ? partyForm() : st === 'partyerror' ? '' : `<button type="button" class="btn btn-sm" data-act="party-new">${icon('plus')}New party</button>`}</div>
            <div class="field"><label class="label" for="tpl">Template</label><select class="select" id="tpl">${tplOptions('p1')}</select></div>
            <p class="small muted">A template applies a saved column mapping to this party’s next file.</p>
          </div>
        </section>
        <div style="grid-area:drop;display:grid;gap:16px;min-width:0">
          <section class="card"><div class="card-content" style="padding:20px">
            <label class="drop" id="drop"${st === 'dragover' ? ' data-over' : ''}>
              <span class="drop-icon">${icon('upload', 'i-lg')}</span>
              <span class="drop-title">Drop a PDF or image file here</span>
              <span class="muted">or <span class="link" style="text-decoration:underline">choose a file</span>. Up to ${LIMITS.mb} MB and ${LIMITS.pages} pages.</span>
              <span class="types"><span class="badge badge-outline">PDF</span><span class="badge badge-outline">JPG</span><span class="badge badge-outline">PNG</span><span class="badge badge-outline">TIFF</span></span>
              <input type="file" id="file" accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff" aria-describedby="drop-msg">
            </label>
            <div id="drop-msg" style="margin-top:12px">${msg ? `<p class="msg-fail" role="alert">${mark('fail')}<span>${msg}${st === 'trial' ? ' <a class="link" href="#/workspace/plans">See plans</a>' : ''}</span></p>` : ''}</div>
            <div id="pw-slot">${st === 'locked' || st === 'wrong' ? pwPrompt('Statement April 2026, locked.pdf', st === 'wrong') : ''}</div>
          </div></section>
          <div id="status-slot">${['queued', 'running', 'done', 'failed'].includes(st) ? jobStatus(st) : ''}</div>
        </div>
      </div>
      <h2 class="section-title">Recent jobs</h2>
      ${recentTable(st)}`;
  }
  function tplOptions(party) {
    const list = TEMPLATES.filter((t) => t.party === party || t.party === null);
    return '<option value="">None</option>' + list.map((t) => `<option value="${t.id}">${esc(t.name)}${t.party === null && party ? ' (any party)' : ''}</option>`).join('');
  }
  const partyForm = (problem) => `<form class="party-new" id="party-form"><div class="field"><label class="label" for="pn">Party name</label><input class="input" id="pn" type="text"></div><button type="submit" class="btn">Add party</button><button type="button" class="btn btn-ghost" data-act="party-cancel">Cancel</button>${problem ? `<p class="msg-fail" role="alert">${mark('fail')}${problem}</p>` : ''}</form>`;
  function mountUpload() {
    const drop = $('#drop'), input = $('#file');
    $('#party').addEventListener('change', (e) => { $('#tpl').innerHTML = tplOptions(e.target.value); });
    ['dragenter', 'dragover'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.setAttribute('data-over', ''); }));
    drop.addEventListener('dragleave', () => drop.removeAttribute('data-over'));
    drop.addEventListener('drop', (e) => { e.preventDefault(); drop.removeAttribute('data-over'); choose(e.dataTransfer.files); });
    input.addEventListener('change', () => { choose(input.files); input.value = ''; });
    bindPartyForm();
  }
  function bindPartyForm() {
    const f = $('#party-form');
    if (!f) return;
    $('#pn', f).focus();
    f.addEventListener('submit', (e) => {
      e.preventDefault();
      const name = $('#pn', f).value.trim();
      if (!name) { $('#party-new').innerHTML = partyForm('Type the party name first, for example the client’s business name.'); bindPartyForm(); return; }
      const p = { id: 'p' + (PARTIES.length + 1), name }; PARTIES.push(p);
      $('#party').innerHTML = partyOptions(p.id); $('#tpl').innerHTML = tplOptions(p.id);
      $('#party-new').innerHTML = `<button type="button" class="btn btn-sm" data-act="party-new">${icon('plus')}New party</button>`;
      toast(`${name} added`, 'ok');
    });
  }
  function choose(files) {
    const list = [...(files || [])];
    const say = (m) => { $('#drop-msg').innerHTML = m ? `<p class="msg-fail" role="alert">${mark('fail')}<span>${esc(m)}</span></p>` : ''; };
    if (!list.length) return;
    if (list.length > 1) return say(uploadMsg.many);
    const f = list[0], ext = (f.name.split('.').pop() || '').toLowerCase();
    if (f.size === 0) return say(`${f.name} is empty. Choose a file that has pages in it.`);
    if (f.size > LIMITS.mb * 1048576) return say(`${f.name} is ${(f.size / 1048576).toFixed(1)} MB. The limit is ${LIMITS.mb} MB. Choose a smaller file, or split the document and upload the parts.`);
    if (!['pdf', 'jpg', 'jpeg', 'png', 'tif', 'tiff'].includes(ext)) return say(`${f.name} is not a type LipiParse can read. Choose a PDF, JPG, PNG or TIFF file.`);
    say('');
    if (/lock/i.test(f.name)) { $('#pw-slot').innerHTML = pwPrompt(f.name, false); $('#pw-in').focus(); return; }
    startJob(f.name);
  }
  let jobTimers = [];
  function startJob(name) {
    jobTimers.forEach(clearTimeout);
    const slot = $('#status-slot'), set = (s) => { if (slot.isConnected) slot.innerHTML = jobStatus(s, name); };
    set('queued');
    jobTimers = [setTimeout(() => set('running'), 1200), setTimeout(() => { set('done'); S.hasJob = true; nav(); }, 3600)];
  }
  document.addEventListener('submit', (e) => {
    if (e.target.id !== 'pw') return;
    e.preventDefault();
    const inp = $('#pw-in'), v = inp.value, name = $('#pw-t').textContent;
    inp.value = ''; // used once, never kept
    if (!v) return;
    if (v === 'wrong') { $('#pw-slot').innerHTML = pwPrompt(name, true); $('#pw-in').focus(); return; }
    $('#pw-slot').innerHTML = ''; startJob(name);
  });

  /* ================= Workspace: job ================= */
  const docLines = () => TRUTH.map((t, i) => `<div class="doc-line" data-i="${i}"><span>${t.d}</span><span lang="${lang(t.n)}">${esc(t.n)}</span><span class="num">${money(t.dr)}</span><span class="num">${money(t.cr)}</span><span class="num">${money(t.b)}</span></div>`).join('');
  function job(q) {
    const st = q.get('state');
    const name = 'Sample bank statement, April 2026.pdf';
    const msgPage = (title, text, alert) => `<div class="card state-page" style="min-height:auto"${alert ? ' role="alert"' : ''}><div class="inner"><h1 style="font-size:1.25rem">${title}</h1><p>${text}</p><a class="btn" href="#/workspace">${icon('upload')}Upload</a></div></div>`;
    if (st === 'none' || !S.hasJob) return msgPage('No job selected', 'Open a job from History, or start a new one.');
    if (st === 'notfound') return msgPage('This job was not found', 'It may have been deleted, or the link is wrong.', true);
    if (st === 'loaderror') return msgPage('This job could not be loaded', 'The service did not answer. Trying again.', true);
    if (['queued', 'running', 'failed', 'checking'].includes(st)) {
      return `${head(esc(name))}<div style="max-width:640px">${jobStatus(st, name)}</div>${st === 'failed' ? '<p style="margin-top:16px"><a class="link" href="#/workspace">Upload another file</a></p>' : ''}`;
    }
    const split = S.mode === 'split';
    return `<nav class="crumbs" aria-label="Breadcrumb"><a href="#/workspace/history">History and search</a>${icon('right')}<span aria-current="page">Current job</span></nav>
      <div class="job-head">
        <div style="min-width:0"><h1>${esc(name)}</h1><p class="muted small">Party: Patel &amp; Co. Sample data.</p></div>
        <div class="row">
          <div class="tabs-list" role="group" aria-label="View"><button type="button" class="tabs-trigger" data-act="mode" data-mode="split" aria-pressed="${split}">Split view</button><button type="button" class="tabs-trigger" data-act="mode" data-mode="editor" aria-pressed="${!split}">Editor</button></div>
          <details class="dropdown"><summary class="btn btn-primary">${icon('download')}Export${icon('chev')}</summary>
            <div class="menu" role="menu"><p class="menu-label" id="exp-note">Export the latest saved revision</p>
              ${[['xlsx', 'Excel'], ['csv', 'CSV'], ['md', 'Markdown']].map(([f, l]) => `<button type="button" role="menuitem" class="menu-item" data-act="export" data-fmt="${l}">${icon('file')}${l}<span class="hint">.${f}</span></button>`).join('')}
            </div></details>
        </div>
      </div>
      <div class="statusbar" id="statusbar" role="status"></div>
      ${st === 'conflict' ? `<div class="alert alert-destructive" role="alert" style="margin-bottom:16px">${mark('fail')}<p class="alert-title">Someone saved a newer revision of this job.</p><p>Your edits are still here and have not been saved. Reload to see the newer revision (your edits will be dropped), or save yours as a new revision on top of it; the other revision stays in the history.</p><div class="row"><button type="button" class="btn btn-sm" data-act="toast" data-msg="Prototype: newer revision reloaded">Reload newer revision</button><button type="button" class="btn btn-ghost btn-sm" data-act="save">Save mine as a new revision</button></div></div>` : ''}
      <div class="job${split ? '' : ' is-editor'}" id="job">
        <section class="card orig" aria-label="Original">
          <div class="card-header" style="padding-bottom:14px"><div><p class="card-title">Original</p><p class="card-description">Read only. Select a row to find its line.</p></div><button type="button" class="btn btn-ghost btn-sm" data-act="toast" data-msg="Prototype: nothing is downloaded">${icon('download')}<span class="sr-only">Download ${esc(name)}</span></button></div>
          <div class="doc-wrap"><div class="doc" id="doc" tabindex="0" aria-label="Original: ${esc(name)}">
            <p class="doc-title" lang="gu">સ્ટેટમેન્ટ ઓફ એકાઉન્ટ</p><p class="doc-meta">Statement of account. Sample bank. 01 Apr 2026 to 30 Apr 2026. Opening balance ${money(OPENING)}</p>
            <div class="doc-line head"><span>Date</span><span>Narration</span><span class="num">Debit</span><span class="num">Credit</span><span class="num">Balance</span></div>${docLines()}
            <p class="doc-note">Closing balance ${money(TRUTH[9].b)}. Sample document.</p></div></div>
        </section>
        <section class="card data" aria-label="Extracted data">
          <div class="toolbar">
            <label class="search">${icon('search')}<span class="sr-only">Search rows</span><input class="input" type="search" id="q" placeholder="Search rows" value="${esc(S.filter)}"></label>
            <div class="row"><button type="button" class="btn btn-ghost" data-act="revert">${icon('undo')}Revert to original</button><button type="button" class="btn" data-act="save">${icon('save')}Save revision</button></div>
          </div>
          <div class="grid-scroll" id="grid-box"></div>
          <div class="grid-foot"><p class="small muted grow" id="foot-note"></p><button type="button" class="btn btn-sm" data-act="tpl-save">${icon('templates')}Save as template</button></div>
        </section>
        <div class="side-panels">
          <section class="card" aria-labelledby="chk-h"><div class="card-header"><div><h2 class="card-title" id="chk-h">Checks</h2><p class="card-description" id="chk-count"></p></div></div><div class="card-content" style="padding-top:10px"><ul class="checks" id="checks"></ul></div></section>
          <section class="card" aria-labelledby="rev-h"><div class="card-header"><div><h2 class="card-title" id="rev-h">Revisions</h2><p class="card-description">Revision 1 is never overwritten.</p></div></div><div class="card-content" style="padding-top:10px"><ol class="revs" id="revs"></ol></div></section>
        </div>
      </div>`;
  }
  function gridHTML() {
    const res = runChecks(S.rows);
    const q = S.filter.trim().toLowerCase();
    const body = S.rows.map((r, i) => {
      const hide = q && !COLS.some(([f]) => (NUMERIC.has(f) ? money(r[f]) : String(r[f] ?? '')).toLowerCase().includes(q));
      return `<tr data-i="${i}" class="${res[i].ok ? '' : 'is-fail'}${i === S.sel ? ' is-sel' : ''}"${hide ? ' hidden' : ''}><td class="c-mk">${stateMark(res[i].ok)}</td><td class="c-n">${i + 1}</td>${COLS.map(([f, h]) => {
        const v = NUMERIC.has(f) ? money(r[f]) : r[f];
        return `<td data-f="${f}" class="${NUMERIC.has(f) ? 'num' : ''}" lang="${lang(String(v))}"><input aria-label="${h}, row ${i + 1}" value="${esc(v)}" spellcheck="false"${NUMERIC.has(f) ? ' inputmode="decimal"' : ''}></td>`;
      }).join('')}</tr>`;
    }).join('');
    return `<table class="grid"><thead><tr><th class="c-mk" scope="col"><span class="sr-only">Check</span></th><th class="c-n" scope="col">#</th>${COLS.map(([f, h]) => `<th scope="col" class="${NUMERIC.has(f) ? 'num' : ''}">${h}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table><p class="empty" id="no-rows" hidden>No rows match. Try another word, or clear the search.</p>`;
  }
  let lastStatus = '';
  function updateJob() {
    const res = runChecks(S.rows), fails = res.filter((c) => !c.ok).length, cur = S.revs[S.revs.length - 1];
    $$('#grid-box tbody tr').forEach((tr) => {
      const i = +tr.dataset.i, ok = res[i].ok;
      tr.classList.toggle('is-fail', !ok);
      const sw = $('.mk-swap', tr); sw.dataset.ok = ok; $('.sr-only', sw).textContent = ok ? 'Agrees' : 'Needs review';
      $$('td[data-f]', tr).forEach((td) => {
        const f = td.dataset.f;
        td.classList.toggle('cell-fail', f === 'b' && !ok);
        td.classList.toggle('is-changed', S.rows[i][f] !== S.saved[i][f]);
      });
    });
    const status = fails ? `${fails} ${fails === 1 ? 'row needs' : 'rows need'} review` : 'All rows pass. Ready to export';
    $('#statusbar').innerHTML = `<span class="badge">Revision ${cur.n}${cur.n > 1 && cur.label !== 'Restored original OCR output' ? ', edited by you' : ''}</span>${S.dirty ? `<span class="badge badge-caution">${icon('pencil')}Unsaved changes</span>` : ''}<span class="st ${status !== lastStatus ? 'fade' : ''} ${fails ? 'st-fail' : 'st-ok'}">${fails ? mark('fail') : mark('ok')}${status}</span>`;
    lastStatus = status;
    $('#chk-count').textContent = `${S.rows.length - fails} of ${S.rows.length} rows pass`;
    const items = res.map((c, i) => ({ c, i })).filter((x) => !x.c.ok).map(({ c, i }) =>
      `<li class="chk is-fail"><button type="button" class="chk-btn" data-act="goto" data-i="${i}">${stateMark(false)}<span><span class="strong chk-title">Row ${i + 1}: balance does not match</span><span class="muted small">Read ${money(S.rows[i].b)}. Previous balance, minus debit, plus credit gives ${money(c.expected)}.</span></span></button></li>`);
    items.push(`<li class="chk"><div class="chk-btn">${stateMark(!fails)}<span><span class="strong chk-title">Running balance</span><span class="muted small">${S.rows.length - fails} of ${S.rows.length} rows agree with the previous balance.</span></span></div></li>`);
    $('#checks').innerHTML = items.join('');
    $('#revs').innerHTML = (S.dirty ? '<li class="unsaved">' + icon('pencil') + 'Your edits, not saved yet</li>' : '') + S.revs.slice().reverse().map((r) => `<li><span class="rev-n">${r.n}</span><span>${r.label}</span></li>`).join('');
    const note = S.dirty ? 'Export saves your edits as a new revision first' : 'Export the latest saved revision';
    $('#foot-note').textContent = note; $('#exp-note').textContent = note;
  }
  function selectRow(i, scroll = true) {
    if (S.sel === i) return;
    S.sel = i;
    $$('#grid-box tr.is-sel').forEach((x) => x.classList.remove('is-sel'));
    $(`#grid-box tr[data-i="${i}"]`)?.classList.add('is-sel');
    $$('#doc .doc-line.hl').forEach((x) => x.classList.remove('hl'));
    const line = $(`#doc .doc-line[data-i="${i}"]`), doc = $('#doc');
    if (!line) return;
    line.classList.add('hl');
    if (scroll && S.mode === 'split') doc.scrollTo({ top: line.offsetTop - doc.clientHeight / 2, behavior: reduce() ? 'auto' : 'smooth' });
  }
  function commit(inp) {
    const td = inp.closest('td'), i = +td.closest('tr').dataset.i, f = td.dataset.f;
    const cur = NUMERIC.has(f) ? money(S.rows[i][f]) : S.rows[i][f];
    if (inp.value === cur) return;
    if (NUMERIC.has(f)) {
      const v = parseMoney(inp.value);
      if (Number.isNaN(v)) { inp.value = cur; toast('Enter a number, for example 2,13,530.00', 'fail'); return; }
      S.rows[i][f] = v; inp.value = money(v);
    } else {
      S.rows[i][f] = inp.value.trim();
      td.lang = lang(inp.value);
    }
    S.dirty = true; updateJob();
  }
  function saveRev(label = 'Edited by you') {
    S.revs.push({ n: S.revs.length + 1, label }); S.saved = clone(S.rows); S.dirty = false;
  }
  function mountJob() {
    if (!$('#grid-box')) return;
    S.sel = null; lastStatus = '';
    $('#grid-box').innerHTML = gridHTML(); updateJob();
    const box = $('#grid-box');
    box.addEventListener('focusin', (e) => { const tr = e.target.closest('tr[data-i]'); if (tr) selectRow(+tr.dataset.i); });
    box.addEventListener('click', (e) => { const tr = e.target.closest('tr[data-i]'); if (tr) selectRow(+tr.dataset.i); });
    box.addEventListener('focusout', (e) => { if (e.target.matches('input')) commit(e.target); });
    box.addEventListener('keydown', (e) => {
      if (!e.target.matches('input')) return;
      if (e.key === 'Enter') { e.preventDefault(); commit(e.target); }
      if (e.key === 'Escape') { const f = e.target.closest('td').dataset.f, i = +e.target.closest('tr').dataset.i; e.target.value = NUMERIC.has(f) ? money(S.rows[i][f]) : S.rows[i][f]; }
    });
    $('#q').addEventListener('input', (e) => {
      S.filter = e.target.value; const q = S.filter.trim().toLowerCase(); let shown = 0;
      $$('#grid-box tbody tr').forEach((tr) => { const i = +tr.dataset.i; const hit = !q || COLS.some(([f]) => (NUMERIC.has(f) ? money(S.rows[i][f]) : String(S.rows[i][f])).toLowerCase().includes(q)); tr.hidden = !hit; shown += hit; });
      $('#no-rows').hidden = shown > 0;
    });
  }

  /* ================= Workspace: history ================= */
  function searchHits(term) {
    const t = term.toLowerCase(), hits = [];
    JOBS.forEach((j) => { if (j.name.toLowerCase().includes(t)) hits.push({ j, row: null, text: j.name }); });
    if (JOBS.some((j) => j.id === 'j1')) TRUTH.forEach((r, i) => { const text = `${r.d}  ${r.n}  ${money(r.dr || r.cr)}  ${money(r.b)}`; if (text.toLowerCase().includes(t)) hits.push({ j: JOBS[0], row: i, text }); });
    return hits;
  }
  const snippet = (text, term) => { const i = text.toLowerCase().indexOf(term.toLowerCase()); return i < 0 ? esc(text) : `${esc(text.slice(0, i))}<mark>${esc(text.slice(i, i + term.length))}</mark>${esc(text.slice(i + term.length))}`; };
  function history(q) {
    return `${head('History and search', 'Every job from the last 30 days. Search finds words inside your documents, in any script.')}
      <div class="card" style="margin-bottom:16px"><div class="filters">
        <div class="field"><span class="label" aria-hidden="true">Search</span><label class="search">${icon('search')}<input class="input" type="search" id="hq" aria-label="Search inside your documents" placeholder="Search inside your documents, for example ભાડું" value="${esc(q.get('q') || '')}"></label></div>
        <div class="field"><label class="label" for="hp">Party</label><select class="select" id="hp">${partyOptions(q.get('party') || '', 'All parties')}</select></div>
      </div></div>
      <div id="hist-note"></div>
      <div id="hist" data-state="${esc(q.get('state') || '')}"></div>`;
  }
  let confirming = null;
  function renderHist() {
    const box = $('#hist'); if (!box) return;
    const st = box.dataset.state, term = $('#hq').value.trim(), party = $('#hp').value;
    if (st === 'loading') { box.innerHTML = `<div class="card table-wrap" aria-busy="true"><table class="table"><thead><tr><th>File</th><th>Party</th><th>Date</th><th>Status</th></tr></thead><tbody>${skeletonRows(5, 4)}</tbody></table><p class="sr-only" role="status">Loading</p></div>`; return; }
    if (st === 'error') { box.innerHTML = `<div class="card">${failBox('History could not be loaded. The service did not answer.')}</div>`; return; }
    if (term) {
      const hits = searchHits(term).filter((h) => !party || h.j.party === party);
      box.innerHTML = `<section class="card" aria-label="Search results">${hits.length ? `<div class="card-header" style="padding-bottom:6px"><p class="card-description" role="status">${hits.length} ${hits.length === 1 ? 'match' : 'matches'}</p></div><ul class="hits">${hits.map((h) =>
        `<li><a class="strong link" href="${jobHref(h.j.id)}" lang="${lang(h.j.name)}">${esc(h.j.name)}</a><span class="muted small"> ${esc(partyName(h.j.party) || 'No party')}, ${h.row === null ? 'Job name' : `row ${h.row + 1}`}</span><p class="tnum" lang="${lang(h.text)}">${snippet(h.text, term)}</p></li>`).join('')}</ul>`
        : empty('search', 'No matches', `No document contains “${esc(term)}”. Try another word, or check the spelling and the party you chose.`)}</section>`;
      return;
    }
    const list = st === 'empty' ? [] : JOBS.filter((j) => !party || j.party === party);
    if (!list.length) {
      box.innerHTML = `<div class="card">${empty('history', party ? 'No jobs for this party yet' : 'No jobs here yet', `${party ? 'Choose All parties, or upload' : 'Upload'} a file and it will appear here.`, `<a class="btn btn-primary" href="#/workspace">${icon('upload')}Upload</a>`)}</div>`;
      return;
    }
    const drive = (j) => j.drive === 'done' ? `${mark('ok')}Saved` : j.drive === 'pending' ? `${icon('clock', 'muted')} Saving` : j.drive === 'failed' ? `${mark('fail')}Failed to save <button type="button" class="btn btn-link small" data-act="drive-retry" data-id="${j.id}" aria-label="Retry saving ${esc(j.name)} to Google Drive">Retry</button>` : '<span class="muted">Off</span>';
    box.innerHTML = `<div class="card table-wrap"><table class="table hover"><thead><tr><th>File</th><th>Party</th><th>Date</th><th>Status</th><th>Drive</th><th><span class="sr-only">Actions</span></th></tr></thead><tbody>${list.map((j) =>
      `<tr><td><a href="${jobHref(j.id)}" lang="${lang(j.name)}">${esc(j.name)}</a>${j.edited ? ' <span class="badge badge-outline">Edited by you</span>' : ''}</td><td>${j.party ? esc(partyName(j.party)) : '<span class="muted">No party</span>'}</td><td class="tnum">${j.date}</td><td>${statusCell(j.status)}</td><td>${drive(j)}</td>
      <td class="row-acts">${confirming === j.id
        ? `<span class="confirm-cell"><span class="small">Delete ${esc(j.name)}? This cannot be undone.</span><button type="button" class="btn btn-destructive btn-sm" data-act="del-yes" data-id="${j.id}">Yes, delete</button><button type="button" class="btn btn-ghost btn-sm" data-act="del-no">Keep it</button></span>`
        : `<a class="btn btn-ghost btn-sm btn-icon" href="${jobHref(j.id)}" aria-label="Preview ${esc(j.name)}" title="Preview">${icon('eye')}</a><button type="button" class="btn btn-ghost btn-sm btn-icon" data-act="toast" data-msg="Prototype: nothing is downloaded" aria-label="Download ${esc(j.name)}" title="Download">${icon('download')}</button><button type="button" class="btn btn-ghost btn-sm btn-icon" data-act="del" data-id="${j.id}" aria-label="Delete ${esc(j.name)}" title="Delete">${icon('trash')}</button>`}</td></tr>`).join('')}</tbody></table></div>`;
  }
  function mountHistory() {
    confirming = null;
    let t;
    $('#hq').addEventListener('input', () => { clearTimeout(t); t = setTimeout(renderHist, 300); });
    $('#hp').addEventListener('change', renderHist);
    renderHist();
  }

  /* ================= Workspace: compare ================= */
  function compare(q) {
    const st = q.get('state');
    if (st === 'unavailable') return unavailable();
    const done = JOBS.filter((j) => j.status === 'done');
    const pre = ['result', 'period'].includes(st);
    const opts = (sel) => '<option value="">Choose a ledger</option>' + done.map((j) => `<option value="${j.id}"${j.id === sel ? ' selected' : ''}>${esc(j.name)}</option>`).join('');
    let pick;
    if (st === 'error') pick = `<div class="card">${failBox('Your files could not be loaded. The service did not answer.')}</div>`;
    else if (st === 'few') pick = `<div class="card">${empty('compare', 'You need two finished files to compare', 'Upload both ledgers first.', `<a class="btn btn-primary" href="#/workspace">${icon('upload')}Upload</a>`)}</div>`;
    else pick = `<div class="card"><div class="cmp-pick">
        <div class="field"><label class="label" for="l1">Ledger 1</label><select class="select" id="l1">${opts(pre ? 'j2' : '')}</select></div>
        <div class="field"><label class="label" for="l2">Ledger 2</label><select class="select" id="l2">${opts(pre ? 'j5' : st === 'same' ? '' : '')}</select></div>
        <button type="button" class="btn btn-primary" id="cmp-go" data-act="compare"${pre ? '' : ' disabled'}>${icon('compare')}Compare</button>
        <p class="msg-fail" id="cmp-same" hidden>${mark('fail')}Choose two different ledgers.</p>
      </div></div>`;
    return `${head('Compare ledgers', 'Choose your ledger and the other party’s. Entries are matched by date and amount and sorted into four lists.')}${pick}<div id="cmp-out">${pre ? cmpResult(st === 'period') : ''}</div>`;
  }
  function cmpResult(period) {
    const groups = [['Matched', 'ok', CMP.matched], ['Only in ledger 1', null, CMP.only1], ['Only in ledger 2', null, CMP.only2], ['Amount differs', 'fail', CMP.differs]];
    return `<section aria-label="Comparison result" style="margin-top:20px">
      ${period ? `<div class="alert alert-warning" role="alert">${icon('alert')}<p class="alert-title">Warning: different periods.</p><p>These two ledgers cover different periods, so many entries will appear under only in one ledger. Check that you chose the right two files.</p></div>` : ''}
      <div class="tiles">${groups.map(([t, m, r]) => `<div class="card tile"><p class="n">${r.length}</p><p>${m ? mark(m) : ''}${t}</p></div>`).join('')}</div>
      <p class="small muted" style="margin-bottom:12px">Sample figures to show the layout.</p>
      <div class="cmp-groups">${groups.map(([t, m, rows], k) => `<section class="card" aria-labelledby="g${k}"><div class="card-header"><h2 class="card-title" id="g${k}">${m ? mark(m) : ''}${t} <span class="muted">(${rows.length})</span></h2></div><div class="card-content" style="padding:8px 8px 8px">
        ${rows.length ? `<div class="table-wrap"><table class="table" aria-labelledby="g${k}"><thead><tr><th>Date</th><th>Narration</th>${k === 3 ? '<th class="num">Ledger 1 amount</th><th class="num">Ledger 2 amount</th>' : '<th class="num">Amount</th>'}</tr></thead><tbody>${rows.map((r) => `<tr><td class="tnum">${r[0]}</td><td lang="${lang(r[1])}">${esc(r[1])}</td>${r.slice(2).map((v) => `<td class="num">${money(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : '<p class="small muted" style="padding:8px">None in this group.</p>'}
      </div></section>`).join('')}</div></section>`;
  }
  function mountCompare() {
    const a = $('#l1'), b = $('#l2');
    if (!a) return;
    const check = () => { const same = a.value && a.value === b.value; $('#cmp-same').hidden = !same; $('#cmp-go').disabled = !a.value || !b.value || same; $('#cmp-out').innerHTML = ''; };
    a.addEventListener('change', check); b.addEventListener('change', check);
  }

  /* ================= Workspace: templates, plans, settings ================= */
  function templates(q) {
    const st = q.get('state');
    if (st === 'unavailable') return unavailable();
    return `${head('Templates', 'A template is the column mapping of a result you have corrected. Save one from a finished job, and it is applied to the next file of that party before you review it.')}
      <div class="card" style="margin-bottom:16px"><div class="filters" style="grid-template-columns:minmax(0,320px)"><div class="field"><label class="label" for="tp">Party</label><select class="select" id="tp">${partyOptions(st === 'empty' ? 'p3' : 'p1')}</select></div></div></div>
      <div id="tpl-list" data-state="${esc(st || '')}"></div>`;
  }
  let tplConfirm = null;
  function renderTemplates() {
    const box = $('#tpl-list'); if (!box) return;
    if (box.dataset.state === 'error') { box.innerHTML = `<div class="card">${failBox('Templates could not be loaded. The service did not answer.')}</div>`; return; }
    const party = $('#tp').value || null, list = TEMPLATES.filter((t) => t.party === party);
    box.innerHTML = list.length ? `<div class="card table-wrap"><table class="table"><thead><tr><th>Name</th><th>Columns</th><th><span class="sr-only">Actions</span></th></tr></thead><tbody>${list.map((t) =>
      `<tr><td class="strong">${esc(t.name)}</td><td><span class="row" style="gap:4px">${t.cols.map((c) => `<span class="badge badge-outline">${c}</span>`).join('')}</span></td><td class="row-acts">${tplConfirm === t.id
        ? `<span class="confirm-cell"><span class="small">Delete ${esc(t.name)}? This cannot be undone.</span><button type="button" class="btn btn-destructive btn-sm" data-act="tdel-yes" data-id="${t.id}">Yes, delete</button><button type="button" class="btn btn-ghost btn-sm" data-act="tdel-no">Keep it</button></span>`
        : `<button type="button" class="btn btn-ghost btn-sm" data-act="tdel" data-id="${t.id}" aria-label="Delete ${esc(t.name)}">${icon('trash')}Delete</button>`}</td></tr>`).join('')}</tbody></table></div>`
      : `<div class="card">${empty('templates', 'No saved templates for this party', 'Open a finished job and choose Save as template.', `<a class="btn" href="${jobHref('j1')}">Open a job</a>`)}</div>`;
  }
  function mountTemplates() { tplConfirm = null; $('#tp')?.addEventListener('change', renderTemplates); renderTemplates(); }

  function plans(q) {
    const st = q.get('state');
    if (st === 'unavailable') return unavailable();
    return `${head('Plans')}
      <div class="plans">
        <section class="card" aria-labelledby="trial-h"><div class="card-header"><h2 class="card-title" id="trial-h">Free trial</h2><span class="badge">Current</span></div><div class="card-content">
          ${st === 'error' ? `<p class="msg-fail">${mark('fail')}Your trial pages could not be loaded. The service did not answer.</p>` : `<p class="small muted">Trial pages left</p><p class="meter"><span class="n">4</span><span class="muted">pages</span></p><p class="small muted">Sample figure.</p>`}
          <p class="small muted" style="margin-top:12px">The trial is capped by pages, not only by time.</p></div></section>
        <section class="card" style="grid-column:span 2" aria-labelledby="later-h"><div class="card-header"><div><h2 class="card-title" id="later-h">Plans and prices are not available yet</h2><p class="card-description">Buying online is not open yet.</p></div></div>
          <div class="card-content"><table class="table"><tbody>
            <tr><td class="strong">Page packs</td><td class="muted">Buy pages and use them any time.</td><td><span class="badge badge-outline">Planned</span></td></tr>
            <tr><td class="strong">Annual plan</td><td class="muted">For after the first subscribers.</td><td><span class="badge badge-outline">Planned</span></td></tr>
            <tr><td class="strong">Firms</td><td class="muted">A firm workspace with its own parties and history.</td><td><span class="badge badge-outline">Planned</span></td></tr>
          </tbody></table></div></section>
      </div>`;
  }

  function settingsView(q) {
    const st = q.get('state');
    if (q.get('drive')) settings.drive = q.get('drive');
    if (st === 'error') return `${head('Settings')}<div class="card">${failBox('Settings could not be loaded. The service did not answer.')}</div>`;
    if (st === 'loading') return `${head('Settings')}<div class="settings" aria-busy="true">${'<div class="card card-content stack"><span class="skeleton" style="width:30%"></span><span class="skeleton"></span><span class="skeleton" style="width:70%"></span></div>'.repeat(2)}</div><p class="sr-only" role="status">Loading</p>`;
    return `${head('Settings')}<div class="settings">
      <section class="card set-account" aria-labelledby="acc-h"><div class="card-header"><h2 class="card-title" id="acc-h">Account</h2></div><div class="card-content row">${avatar(USER, 'avatar-lg')}<div><p class="strong">${esc(USER.email)}</p><p class="small muted">Signed in with Google. Your photo and email come from your Google account.</p></div></div></section>
      <section class="card" aria-labelledby="set-h"><div class="card-header"><h2 class="card-title" id="set-h">History</h2></div><div class="card-content stack" id="hist-set"></div></section>
      <section class="card" aria-labelledby="drv-h"><div class="card-header"><div class="row">${icon('drive')}<h2 class="card-title" id="drv-h">Google Drive</h2></div></div><div class="card-content stack" id="drive-set"></div></section>
    </div>`;
  }
  function renderSettings() {
    const h = $('#hist-set'); if (!h) return;
    h.innerHTML = `<div class="set-row"><label class="switch"><input type="checkbox" role="switch" id="keep"${settings.keep ? ' checked' : ''}><span class="switch-ui" aria-hidden="true"></span><span>Keep history</span><span class="switch-state" aria-hidden="true">${settings.keep ? 'On' : 'Off'}</span></label></div>
      <p class="small muted" role="status">${settings.keep ? 'Files and results are kept 30 days on our server, then deleted. Every stored file is protected with strong encryption. You can delete any job at once from History.' : 'History is off. Your files are deleted after 7 days. Switch it back on before then to cancel.'}</p>`;
    $('#keep').addEventListener('change', (e) => {
      if (e.target.checked) { settings.keep = true; renderSettings(); toast('History is on', 'ok'); return; }
      e.target.checked = true;
      dialog(`<div class="dialog-body" role="alertdialog" aria-labelledby="ho-t" aria-describedby="ho-d"><h2 id="ho-t">Turn history off?</h2><p id="ho-d">Your files, results and search data are kept for 7 days from now, then deleted. After that they cannot be recovered, and turning history on again starts with an empty history. New jobs are deleted by the same 7-day rule. Switch history back on within 7 days to cancel the deletion.</p></div>
        <div class="dialog-footer"><button type="button" class="btn btn-destructive" id="ho-yes">Turn history off</button><button type="button" class="btn btn-primary" data-close autofocus>Keep history on</button></div>`,
      (d) => $('#ho-yes', d).addEventListener('click', () => { settings.keep = false; d.close(); renderSettings(); $('#keep').focus(); }));
    });
    const n = settings.note;
    const note = n ? `<div role="${n.kind === 'fail' ? 'alert' : 'status'}" class="alert ${n.kind === 'fail' ? 'alert-destructive' : n.kind === 'ok' ? 'alert-success' : ''}">${n.kind === 'info' ? icon('alert') : mark(n.kind)}<p class="alert-title">${n.text}</p>${n.retry ? '<div class="row"><button type="button" class="btn btn-sm" data-act="drive-connect">Try again</button></div>' : ''}</div>` : '';
    const folder = '<span class="mono">LipiParse/</span>';
    const d = settings.drive;
    $('#drive-set').innerHTML = d === 'off'
      ? `<p class="muted">Not available on this service yet. When it is, you can save originals and results to a ${folder} folder in your own Drive.</p>`
      : d === 'connected'
        ? `${note}<p class="status-line">${mark('ok')}<span>Connected. Originals and results are saved to a ${folder} folder in your Drive when you export.</span></p>
          <p class="small muted">Disconnecting stops saving. What is already in your Drive stays there, and it is yours.</p>
          <label class="check"><input type="checkbox" id="wipe"${settings.wipe ? ' checked' : ''}><span>Also delete my files from this service</span></label>
          ${settings.wipe ? '<p class="small muted">Deletes your jobs stored here: originals, results and search data. Copies already in your Drive are not touched.</p>' : ''}
          <div><button type="button" class="btn" data-act="drive-disconnect">Disconnect Google Drive</button></div>`
        : `${note}${d === 'reconnect'
          ? `<p class="status-line" role="status">${mark('fail')}<span>Google Drive stopped working, so new files are not being saved. Reconnect to start saving again. Files already in your Drive are not affected.</span></p><div><button type="button" class="btn btn-primary" data-act="drive-connect">Reconnect Drive</button></div>`
          : `<p class="muted">Not connected. Connect it to save originals and results to a ${folder} folder in your own Drive. LipiParse can only see the files it creates there.</p><div><button type="button" class="btn btn-primary" data-act="drive-connect">${icon('drive')}Connect Google Drive</button></div>`}`;
    $('#wipe')?.addEventListener('change', (e) => { settings.wipe = e.target.checked; renderSettings(); $('#wipe').focus(); });
  }
  function mountSettings(q) {
    settings.note = { cancelled: { kind: 'info', text: 'Drive connection was cancelled. Nothing was changed.' }, failed: { kind: 'fail', text: 'Google Drive could not be connected. The service did not answer.', retry: true }, connected: null }[q.get('note')] || null;
    if (q.get('drive') === 'connected' && q.get('note') === 'new') settings.note = { kind: 'ok', text: 'Google Drive is connected.' };
    renderSettings();
  }

  /* ================= Prototype index of every screen ================= */
  const SCREENS = [
    ['Public', [['#/', 'Home with sample-row demo'], ['#/login', 'Sign in'], ['#/login?state=gsi-failed', 'Sign in: Google script failed'], ['#/login?state=unconfigured', 'Sign in: not set up'], ['#/bank-statements', 'Bank statements'], ['#/invoices', 'Invoices'], ['#/audit-ledger', 'Audit ledger'], ['#/pricing', 'Pricing'], ['#/privacy', 'Privacy'], ['#/convert/pdf-to-excel', 'Convert PDF to Excel'], ['#/how-to/bank-statement-to-excel', 'How to convert a bank statement'], ['#/nowhere', '404 page not found'], ['#/down', 'Service unreachable']]],
    ['Upload', [['#/workspace', 'Upload'], ['#/workspace?state=new', 'First visit: no jobs, no current job'], ['#/workspace?state=dragover', 'Drag over'], ['#/workspace?state=newparty', 'New party form'], ['#/workspace?state=partyerror', 'Parties could not load'], ['#/workspace?state=locked', 'Locked PDF password'], ['#/workspace?state=wrong', 'Wrong password'], ['#/workspace?state=queued', 'Queued'], ['#/workspace?state=running', 'Running'], ['#/workspace?state=done', 'Done'], ['#/workspace?state=failed', 'Failed'], ['#/workspace?state=toolarge', 'File too large'], ['#/workspace?state=type', 'Unsupported type'], ['#/workspace?state=many', 'More than one file'], ['#/workspace?state=trial', 'Trial used up'], ['#/workspace?state=recenterror', 'Recent jobs could not load']]],
    ['Job', [['#/workspace/job?id=j1', 'Job: original beside data, checks, revisions'], ['#/workspace/job?state=conflict', 'Edit conflict'], ['#/workspace/job?state=queued', 'Queued'], ['#/workspace/job?state=running', 'Running'], ['#/workspace/job?state=failed', 'Failed'], ['#/workspace/job?state=none', 'No job selected'], ['#/workspace/job?state=notfound', 'Job not found'], ['#/workspace/job?state=loaderror', 'Job could not load']]],
    ['History', [['#/workspace/history', 'History'], ['#/workspace/history?q=ભાડું', 'Search in Gujarati'], ['#/workspace/history?q=zzz', 'Search, no matches'], ['#/workspace/history?state=empty', 'Empty'], ['#/workspace/history?state=loading', 'Loading'], ['#/workspace/history?state=error', 'Could not load']]],
    ['Compare', [['#/workspace/compare', 'Pick two ledgers'], ['#/workspace/compare?state=result', 'Result'], ['#/workspace/compare?state=period', 'Result, different periods'], ['#/workspace/compare?state=few', 'Fewer than two files'], ['#/workspace/compare?state=error', 'Could not load'], ['#/workspace/compare?state=unavailable', 'Not available on this service']]],
    ['Templates, plans, settings', [['#/workspace/templates', 'Templates'], ['#/workspace/templates?state=empty', 'Templates: empty'], ['#/workspace/templates?state=error', 'Templates: could not load'], ['#/workspace/plans', 'Plans'], ['#/workspace/plans?state=error', 'Plans: trial pages could not load'], ['#/workspace/settings', 'Settings: Drive not connected'], ['#/workspace/settings?drive=connected&note=new', 'Drive connected'], ['#/workspace/settings?drive=reconnect', 'Drive needs reconnecting'], ['#/workspace/settings?note=cancelled', 'Drive connection cancelled'], ['#/workspace/settings?note=failed', 'Drive connection failed'], ['#/workspace/settings?drive=off', 'Drive not offered'], ['#/workspace/settings?state=loading', 'Loading'], ['#/workspace/settings?state=error', 'Could not load']]],
  ];
  const screens = () => `<div class="wrap" style="padding:40px 0 80px">${head('Prototype screens', 'Every route and state. Add ?dir=a or ?dir=b and &amp;mode=light or &amp;mode=dark before the # to fix a direction, for example index.html?dir=b&amp;mode=dark#/workspace/job')}
    <p style="margin-bottom:24px"><a class="link" href="current/index.html">Current implemented UI</a> <span class="muted small">Screenshots of the React app running on its mock backend, not clickable.</span></p>
    <div class="screens">${SCREENS.map(([g, l]) => `<section><h2>${g}</h2><ul>${l.map(([h, t]) => `<li><a class="link" href="${h}">${t}</a> <code>${esc(h)}</code></li>`).join('')}</ul></section>`).join('')}</div></div>`;

  /* ================= Clicks (delegated) ================= */
  const ACT = {
    toast: (b) => toast(b.dataset.msg),
    mode: (b) => { S.mode = b.dataset.mode; store('lp-job-view', S.mode); $('#job').classList.toggle('is-editor', S.mode === 'editor'); $$('[data-act="mode"]').forEach((x) => x.setAttribute('aria-pressed', String(x === b))); },
    save: () => { if (!S.dirty) return toast('No changes to save'); saveRev(); updateJob(); toast(`Saved as revision ${S.revs.length}`, 'ok'); },
    revert: () => { S.rows = clone(OCR); saveRev('Restored original OCR output'); S.filter = ''; $('#q').value = ''; $('#grid-box').innerHTML = gridHTML(); S.sel = null; updateJob(); toast('Original restored as a new revision'); },
    export: (b) => { b.closest('details').open = false; if (S.dirty) { saveRev(); updateJob(); } toast(`${b.dataset.fmt} export of revision ${S.revs.length}. Prototype: nothing is downloaded`, 'ok'); },
    goto: (b) => {
      const i = +b.dataset.i; S.filter = ''; $('#q').value = ''; $$('#grid-box tbody tr').forEach((tr) => { tr.hidden = false; }); $('#no-rows').hidden = true;
      const tr = $(`#grid-box tr[data-i="${i}"]`); tr.scrollIntoView({ behavior: reduce() ? 'auto' : 'smooth', block: 'center' });
      $('td[data-f="b"] input', tr).focus({ preventScroll: true }); selectRow(i);
    },
    'tpl-save': () => dialog(`<form method="dialog" id="tpl-form"><div class="dialog-body"><h2>Save as template</h2><p>The column mapping of this result is applied to the next file of Patel &amp; Co before you review it.</p>
        <div class="field" style="margin-top:14px"><label class="label" for="tn">Template name</label><input class="input" id="tn" type="text" placeholder="For example the bank and layout" autofocus></div><p id="tn-err" class="msg-fail" role="alert" style="margin-top:8px" hidden>${mark('fail')}Name the template first, for example the bank and layout.</p></div>
        <div class="dialog-footer"><button type="button" class="btn btn-ghost" data-close>Cancel</button><button type="submit" class="btn btn-primary">Save template</button></div></form>`,
    (d) => $('#tpl-form', d).addEventListener('submit', (e) => {
      const name = $('#tn', d).value.trim();
      if (!name) { e.preventDefault(); $('#tn-err', d).hidden = false; $('#tn', d).focus(); return; }
      TEMPLATES.push({ id: 't' + Date.now(), name, party: 'p1', cols: COLS.map((c) => c[1]) }); toast(`Template ${name} saved`, 'ok');
    })),
    'party-new': () => { $('#party-new').innerHTML = partyForm(); bindPartyForm(); },
    'party-cancel': () => { $('#party-new').innerHTML = `<button type="button" class="btn btn-sm" data-act="party-new">${icon('plus')}New party</button>`; },
    'pw-cancel': () => { $('#pw-slot').innerHTML = ''; },
    del: (b) => { confirming = b.dataset.id; renderHist(); $('[data-act="del-no"]')?.focus(); },
    'del-no': () => { confirming = null; renderHist(); },
    'del-yes': (b) => { const j = JOBS.find((x) => x.id === b.dataset.id); JOBS = JOBS.filter((x) => x !== j); confirming = null; renderHist(); toast(`${j.name} deleted`); },
    'drive-retry': (b) => { JOBS.find((x) => x.id === b.dataset.id).drive = 'pending'; renderHist(); toast('Saving to Google Drive again'); },
    tdel: (b) => { tplConfirm = b.dataset.id; renderTemplates(); $('[data-act="tdel-no"]')?.focus(); },
    'tdel-no': () => { tplConfirm = null; renderTemplates(); },
    'tdel-yes': (b) => { const t = TEMPLATES.find((x) => x.id === b.dataset.id); TEMPLATES = TEMPLATES.filter((x) => x !== t); tplConfirm = null; renderTemplates(); toast(`Template ${t.name} deleted`); },
    compare: () => { $('#cmp-out').innerHTML = '<p class="muted" role="status" style="margin-top:16px">Comparing</p>'; setTimeout(() => { $('#cmp-out').innerHTML = cmpResult(false); }, 500); },
    'drive-connect': () => { toast('Prototype: this goes to Google’s consent page, then back here'); setTimeout(() => { settings.drive = 'connected'; settings.note = { kind: 'ok', text: 'Google Drive is connected.' }; renderSettings(); }, 900); },
    'drive-disconnect': () => {
      const done = (wiped) => { settings.drive = 'none'; settings.note = { kind: 'ok', text: wiped ? `Google Drive is disconnected. ${JOBS.length} jobs were deleted from this service. What is in your Drive stays there.` : 'Google Drive is disconnected. What is in your Drive stays there.' }; if (wiped) JOBS = []; settings.wipe = false; renderSettings(); };
      if (!settings.wipe) return done(false);
      dialog(`<div class="dialog-body" role="alertdialog" aria-labelledby="dw-t"><h2 id="dw-t">Delete your files from this service?</h2><p>Every job you have uploaded here, with its results, is deleted now. It cannot be recovered. Your Google Drive copies stay.</p></div>
        <div class="dialog-footer"><button type="button" class="btn btn-destructive" id="dw-yes">Disconnect and delete my files</button><button type="button" class="btn btn-primary" data-close autofocus>Cancel</button></div>`,
      (d) => $('#dw-yes', d).addEventListener('click', () => { d.close(); done(true); }));
    },
  };
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-act]');
    if (b && ACT[b.dataset.act]) ACT[b.dataset.act](b);
    $$('details.dropdown[open]').forEach((d) => { if (!d.contains(e.target)) d.open = false; });
  });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    $$('details.dropdown[open]').forEach((d) => { d.open = false; $('summary', d).focus(); });
  });

  /* ================= Navigation, mode, direction ================= */
  const root = document.documentElement;
  const NAV = [
    [null, [['workspace', 'Upload', 'upload'], ['workspace/job', 'Current job', 'file'], ['workspace/history', 'History and search', 'history']]],
    ['Tools', [['workspace/templates', 'Templates', 'templates'], ['workspace/compare', 'Compare ledgers', 'compare']]],
    ['Account', [['workspace/plans', 'Plans', 'plans'], ['workspace/settings', 'Settings', 'settings']]],
  ];
  function nav(path = parse().path) {
    const appNav = NAV.map(([label, items]) => (label ? `<p class="side-label">${label}</p>` : '') + items.map(([p, t, ic]) =>
      p === 'workspace/job' && !S.hasJob ? `<span class="nav-off" aria-disabled="true" title="Upload a file to start a job">${icon(ic)}${t}</span>`
        : `<a href="#/${p}${p === 'workspace/job' ? '?id=j1' : ''}"${p === path ? ' aria-current="page"' : ''}>${icon(ic)}${t}</a>`).join('')).join('');
    $('#side-nav').innerHTML = appNav;
    $('.user-chip').innerHTML = who(); $('.side-foot .who').innerHTML = who();
    $('#sheet-nav').innerHTML = path.startsWith('workspace') ? appNav + `<p class="side-label">Signed in as</p><div class="who">${who()}</div><a href="#/">${icon('out')}Sign out</a>`
      : $$('#pub-nav a').map((a) => a.outerHTML).join('') + `<a href="#/login">Sign in</a><a class="btn btn-primary" style="margin-top:12px;color:var(--primary-foreground)" href="#/workspace">${icon('upload')}Upload a file</a>`;
    $$('#pub-nav a').forEach((a) => (a.getAttribute('href') === '#/' + path ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
  }
  function syncMode() {
    const dark = root.dataset.mode === 'dark', b = $('#mode-btn');
    b.setAttribute('aria-pressed', String(dark)); $('use', b).setAttribute('href', dark ? '#i-sun' : '#i-moon');
    $$('[data-dir-btn]').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.dirBtn === root.dataset.dir)));
  }
  $('#mode-btn').addEventListener('click', () => { root.dataset.mode = root.dataset.mode === 'dark' ? 'light' : 'dark'; store('lp-mode', root.dataset.mode); syncMode(); });
  $$('[data-dir-btn]').forEach((b) => b.addEventListener('click', () => { root.dataset.dir = b.dataset.dirBtn; store('lp-dir', root.dataset.dir); syncMode(); }));
  $('#menu-btn').addEventListener('click', () => $('#sheet').showModal());
  $('#sheet').addEventListener('click', (e) => { if (e.target.closest('a, [data-close]') || e.target === e.currentTarget) $('#sheet').close(); });

  function parse() {
    const [p, qs] = location.hash.replace(/^#\/?/, '').split('?');
    return { path: decodeURIComponent(p || '').replace(/\/+$/, ''), q: new URLSearchParams(qs || '') };
  }
  const ROUTES = {
    '': [home, 'LipiParse: checked Excel from PDFs and scans', mountHome], login: [login, 'Sign in'], down: [down, 'Service unreachable'], screens: [screens, 'Prototype screens'],
    workspace: [upload, 'Upload', mountUpload], 'workspace/job': [job, 'Job', mountJob], 'workspace/history': [history, 'History and search', mountHistory],
    'workspace/compare': [compare, 'Compare ledgers', mountCompare], 'workspace/templates': [templates, 'Templates', mountTemplates], 'workspace/plans': [plans, 'Plans'], 'workspace/settings': [settingsView, 'Settings', mountSettings],
  };
  Object.keys(CONTENT).forEach((k) => { ROUTES[k] = [() => content(k), CONTENT[k].t]; });
  let first = true;
  function route() {
    const { path, q } = parse();
    const r = ROUTES[path] || [notFound, 'Page not found'];
    clearTimeout(demoTimer);
    if ($('#sheet').open) $('#sheet').close();
    if ($('#dialog').open) $('#dialog').close();
    document.body.classList.toggle('in-app', path.startsWith('workspace'));
    const main = $('#main');
    main.innerHTML = `<div class="view">${r[0](q)}</div>`;
    r[2]?.(q);
    nav(path);
    document.title = path === '' ? r[1] : `${r[1]} | LipiParse`;
    if (!first) { window.scrollTo(0, 0); main.focus({ preventScroll: true }); }
    first = false;
  }
  window.addEventListener('hashchange', route);
  syncMode(); route();
})();
