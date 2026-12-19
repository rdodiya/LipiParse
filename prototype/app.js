// LipiParse prototype. All data is sample data.
(() => {
  const inr = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const fmt = (n) => (n === 0 ? '' : inr.format(n));
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  const OPENING = 124500;
  // Truth = what the original document says. Row 7's balance is misread by OCR as 213,630.
  const TRUTH = [
    { d: '02 Apr', n: 'UPI / Sharma Traders', dr: 12000, cr: 0, b: 112500 },
    { d: '03 Apr', n: 'NEFT / ગ્રાહક ચુકવણી, Patel & Co', dr: 0, cr: 45000, b: 157500 },
    { d: '05 Apr', n: 'ભાડું, દુકાન નં. 4', dr: 18000, cr: 0, b: 139500 },
    { d: '08 Apr', n: 'GST payment, CGST', dr: 9450, cr: 0, b: 130050 },
    { d: '09 Apr', n: 'IMPS / मेहता टेक्सटाइल्स', dr: 0, cr: 27300, b: 157350 },
    { d: '12 Apr', n: 'વીજળી બિલ', dr: 3820, cr: 0, b: 153530 },
    { d: '15 Apr', n: 'NEFT / Shah Brothers', dr: 0, cr: 60000, b: 213530 },
    { d: '18 Apr', n: 'ચેક ક્લિયરિંગ 004512', dr: 15000, cr: 0, b: 198530 },
    { d: '21 Apr', n: 'UPI / Chai Point', dr: 240, cr: 0, b: 198290 },
    { d: '25 Apr', n: 'કર્મચારી પગાર', dr: 42000, cr: 0, b: 156290 },
  ];
  const clone = (r) => r.map((x) => ({ ...x }));
  const OCR = clone(TRUTH); OCR[6].b = 213630;
  const BAD = 6;

  let rows = clone(OCR);
  let saved = clone(OCR);
  let revs = [{ n: 1, label: 'Original OCR output' }];
  let dirty = false;
  let selected = BAD;
  let filter = '';

  function runChecks(list) {
    let prev = OPENING;
    return list.map((r) => {
      const expected = Math.round((prev - r.dr + r.cr) * 100) / 100;
      const ok = Math.abs(r.b - expected) < 0.005;
      prev = ok ? r.b : expected;
      return { ok, expected };
    });
  }

  const MK = {
    ok: '<span class="mk mk-ok" title="Agrees"><svg class="i"><use href="#i-tick"/></svg><span class="sr">Agrees</span></span>',
    fail: '<span class="mk mk-fail" title="Needs review"><svg class="i"><use href="#i-cross"/></svg><span class="sr">Needs review</span></span>',
  };

  /* ---------- grid ---------- */
  function gridHTML(indices, editable = true) {
    const res = runChecks(rows);
    const head = '<tr><th class="c-mk"><span class="sr">Check</span></th><th class="c-n">#</th><th>Date</th><th>Narration</th><th class="num">Debit</th><th class="num">Credit</th><th class="num">Balance</th></tr>';
    const body = indices.map((i) => {
      const r = rows[i], c = res[i];
      const ed = editable ? ' contenteditable="true" spellcheck="false" role="textbox"' : '';
      const changed = OCR[i] && (r.b !== OCR[i].b || r.n !== OCR[i].n || r.dr !== OCR[i].dr || r.cr !== OCR[i].cr || r.d !== OCR[i].d);
      return `<tr data-i="${i}" class="${c.ok ? '' : 'is-fail'} ${i === selected ? 'is-sel' : ''} ${changed ? 'is-changed' : ''}">
        <td class="c-mk">${c.ok ? MK.ok : MK.fail}</td>
        <td class="c-n">${i + 1}</td>
        <td${ed} data-f="d">${r.d}</td>
        <td${ed} data-f="n" lang="${/[઀-૿]/.test(r.n) ? 'gu' : /[ऀ-ॿ]/.test(r.n) ? 'hi' : 'en'}">${r.n}</td>
        <td${ed} data-f="dr" class="num">${fmt(r.dr)}</td>
        <td${ed} data-f="cr" class="num">${fmt(r.cr)}</td>
        <td${ed} data-f="b" class="num ${c.ok ? '' : 'cell-fail'}">${fmt(r.b)}</td>
      </tr>`;
    }).join('');
    return `<table class="grid"><thead>${head}</thead><tbody>${body}</tbody></table>`;
  }

  function visibleIdx() {
    const q = filter.trim().toLowerCase();
    return rows.map((_, i) => i).filter((i) => !q || (rows[i].n + ' ' + rows[i].d).toLowerCase().includes(q));
  }

  function renderAll() {
    $('#grid').innerHTML = gridHTML(visibleIdx());
    $('#mini-grid').innerHTML = gridHTML([5, 6, 7]);
    renderChecks(); renderDoc(); renderStatus(); renderMini();
  }

  function parseNum(t) {
    const s = t.replace(/[,\s₹]/g, '');
    if (s === '') return 0;
    return /^-?\d+(\.\d{1,2})?$/.test(s) ? Number(s) : NaN;
  }

  function onEdit(e) {
    const td = e.target.closest('td[data-f]');
    if (!td) return;
    const i = Number(td.closest('tr').dataset.i), f = td.dataset.f;
    const text = td.textContent.trim();
    if (f === 'd' || f === 'n') {
      if (rows[i][f] === text) return;
      rows[i][f] = text;
    } else {
      const v = parseNum(text);
      if (Number.isNaN(v)) { toast('Enter a number, for example 2,13,530.00'); renderAll(); return; }
      if (rows[i][f] === v) { td.textContent = fmt(v); return; }
      rows[i][f] = v;
    }
    dirty = true; selected = i; renderAll();
  }

  function onKey(e) {
    if (e.key === 'Enter' && e.target.matches('td[contenteditable]')) { e.preventDefault(); e.target.blur(); }
  }
  function onSelect(e) {
    const tr = e.target.closest('tbody tr[data-i]');
    if (!tr) return;
    const i = Number(tr.dataset.i);
    if (i !== selected) { selected = i; $$('tr.is-sel').forEach((x) => x.classList.remove('is-sel')); $$(`tr[data-i="${i}"]`).forEach((x) => x.classList.add('is-sel')); renderDoc(); }
  }

  ['#grid', '#mini-grid'].forEach((s) => {
    const el = $(s);
    el.addEventListener('focusout', onEdit);
    el.addEventListener('keydown', onKey);
    el.addEventListener('click', onSelect);
    el.addEventListener('focusin', onSelect);
  });

  /* ---------- original, checks, status ---------- */
  function renderDoc() {
    const lines = TRUTH.map((t, i) => `<div class="doc-row ${i === selected ? 'is-sel' : ''}" data-i="${i}"><span>${t.d}</span><span lang="${/[઀-૿]/.test(t.n) ? 'gu' : /[ऀ-ॿ]/.test(t.n) ? 'hi' : 'en'}">${t.n}</span><span class="num">${fmt(t.dr)}</span><span class="num">${fmt(t.cr)}</span><span class="num">${fmt(t.b)}</span></div>`).join('');
    $('#doc').innerHTML = `
      <p class="doc-title">સ્ટેટમેન્ટ ઓફ એકાઉન્ટ <span class="muted">Statement of account</span></p>
      <p class="doc-meta">Sample bank. 01 Apr 2026 to 30 Apr 2026. Opening balance ${inr.format(OPENING)}</p>
      <div class="doc-row doc-head"><span>Date</span><span>Narration</span><span class="num">Debit</span><span class="num">Credit</span><span class="num">Balance</span></div>${lines}`;
    const strip = TRUTH[BAD];
    $('#orig-strip').innerHTML = `<div class="doc-row"><span>${strip.d}</span><span>${strip.n}</span><span class="num">${fmt(strip.dr)}</span><span class="num">${fmt(strip.cr)}</span><span class="num">${fmt(strip.b)}</span></div><p class="muted small">Original, row 7</p>`;
  }

  function renderChecks() {
    const res = runChecks(rows);
    const fails = res.map((c, i) => ({ c, i })).filter((x) => !x.c.ok);
    $('#check-count').textContent = fails.length ? `${rows.length - fails.length} of ${rows.length} rows pass` : `All ${rows.length} rows pass`;
    const items = fails.map(({ c, i }) => `<li class="chk is-fail" data-i="${i}">${MK.fail}<div><p class="strong">Row ${i + 1}: balance does not match</p><p class="muted small">Read ${fmt(rows[i].b)}. Previous balance, minus debit, plus credit gives ${fmt(c.expected)}.</p></div></li>`);
    items.push(`<li class="chk">${MK.ok}<div><p class="strong">Running balance</p><p class="muted small">${rows.length - fails.length} rows agree with the previous balance</p></div></li>`);
    $('#checks').innerHTML = items.join('');
    $$('#checks .chk.is-fail').forEach((li) => li.addEventListener('click', () => { selected = Number(li.dataset.i); renderAll(); }));
    $('#rev-list').innerHTML = revs.slice().reverse().map((r) => `<li><span class="mono">${r.n}</span> ${r.label}</li>`).join('') + (dirty ? '<li class="unsaved">Unsaved changes</li>' : '');
  }

  function renderStatus() {
    const res = runChecks(rows), n = res.filter((c) => !c.ok).length;
    const cur = revs[revs.length - 1];
    $('#statusbar').innerHTML = `<span class="rev-pill">Revision ${cur.n}${cur.n > 1 ? ', edited by you' : ''}</span>` +
      (dirty ? '<span class="unsaved-pill">Unsaved changes</span>' : '') +
      `<span class="${n ? 'st-fail' : 'st-ok'}">${n ? `${n} row needs review` : 'All rows pass. Ready to export'}</span>`;
  }

  function renderMini() {
    const res = runChecks(rows);
    $('#mini-status').innerHTML = res[BAD].ok ? `${MK.ok} Row 7 now agrees with the original. Revision saved as edited by you.` : `${MK.fail} Row 7: read 2,13,630.00. The original says 2,13,530.00.`;
  }

  /* ---------- actions ---------- */
  $('#save').addEventListener('click', () => {
    if (!dirty) { toast('No changes to save'); return; }
    revs.push({ n: revs.length + 1, label: 'Edited by you' }); saved = clone(rows); dirty = false; renderAll(); toast(`Saved as revision ${revs.length}`);
  });
  $('#revert').addEventListener('click', () => {
    rows = clone(OCR); dirty = false; revs.push({ n: revs.length + 1, label: 'Restored original OCR output' }); renderAll(); toast('Original restored as a new revision');
  });
  $$('[data-export]').forEach((b) => b.addEventListener('click', () => {
    if (dirty) { revs.push({ n: revs.length + 1, label: 'Edited by you' }); dirty = false; renderAll(); }
    toast(`${b.dataset.export} export of revision ${revs.length} (prototype)`);
  }));
  $('#q').addEventListener('input', (e) => { filter = e.target.value; $('#grid').innerHTML = gridHTML(visibleIdx()); });
  $$('[data-mode]').forEach((b) => b.addEventListener('click', () => {
    $$('[data-mode]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    $('#job').classList.toggle('is-editor', b.dataset.mode === 'editor');
  }));
  $('#file').addEventListener('change', (e) => { const f = e.target.files[0]; $('#drop-msg').textContent = f ? `${f.name}, ${(f.size / 1024).toFixed(0)} KB (prototype: nothing is uploaded)` : 'No file chosen.'; });
  $('#keep').addEventListener('change', (e) => { $('#keep-note').textContent = e.target.checked ? 'Files and results are kept 30 days.' : 'History is off. Your files are deleted after 7 days. Switch it back on before then to cancel.'; });
  $('#drive').addEventListener('click', () => toast('Prototype: Google Drive connection is not built'));

  let tt;
  function toast(m) { const t = $('#toast'); t.textContent = m; t.classList.add('on'); clearTimeout(tt); tt = setTimeout(() => t.classList.remove('on'), 2800); }

  /* ---------- static lists ---------- */
  const JOBS = [
    ['Sample bank statement, April 2026.pdf', 'Patel & Co', '19 Dec 2026', 'Needs review', ''],
    ['Cash credit ledger, Q2.pdf', 'Mehta Textiles', '17 Dec 2026', 'Done', 'Saved'],
    ['Purchase invoice 1182.jpg', 'Shah Brothers', '14 Dec 2026', 'Done', 'Saved'],
    ['ભાડા કરાર.pdf', 'Patel & Co', '09 Dec 2026', 'Failed: password needed', ''],
    ['Statement March 2026.pdf', 'Mehta Textiles', '02 Dec 2026', 'Done', 'Failed, retry'],
    ['Holdings summary.pdf', 'No party', '21 Nov 2026', 'Done', ''],
  ];
  const stMark = (s) => (s.startsWith('Done') ? MK.ok : s.startsWith('Failed') || s === 'Needs review' ? MK.fail : '');

  $('#recent').innerHTML = rowsTable(JOBS.slice(0, 3), false);
  function rowsTable(list, actions = true) {
    return `<table class="plain jobs"><thead><tr><th>File</th><th>Party</th><th>Date</th><th>Status</th><th>Drive</th>${actions ? '<th class="num"><span class="sr">Actions</span></th>' : ''}</tr></thead><tbody>${list.map((j) =>
      `<tr><td><a href="#/job" lang="${/[઀-૿]/.test(j[0]) ? 'gu' : 'en'}">${j[0]}</a></td><td>${j[1]}</td><td class="num-l">${j[2]}</td><td>${stMark(j[3])} ${j[3]}</td><td>${j[4] || '<span class="muted">Off</span>'}</td>${actions ? '<td class="num acts"><a class="icon-btn" href="#/job" title="Preview"><svg class="i"><use href="#i-eye"/></svg><span class="sr">Preview</span></a><button class="icon-btn" type="button" title="Download"><svg class="i"><use href="#i-download"/></svg><span class="sr">Download</span></button><button class="icon-btn" type="button" title="Delete"><svg class="i"><use href="#i-trash"/></svg><span class="sr">Delete</span></button></td>' : ''}</tr>`).join('')}</tbody></table>`;
  }
  function renderHist() {
    const q = $('#hq').value.trim().toLowerCase(), p = $('#hparty').value;
    const list = JOBS.filter((j) => (!p || j[1] === p) && (!q || (j[0] + j[1]).toLowerCase().includes(q) || (q.length > 2 && TRUTH.some((t) => t.n.toLowerCase().includes(q)) && j[0].startsWith('Sample'))));
    $('#hist').innerHTML = list.length ? rowsTable(list) : '<p class="empty">No jobs match. Try another word, or choose All parties.</p>';
  }
  $('#hq').addEventListener('input', renderHist); $('#hparty').addEventListener('change', renderHist); renderHist();

  const PAGES = {
    bank: { t: 'Bank statements to checked Excel', lead: 'Upload a statement as a PDF, scan or phone photo. LipiParse reads the rows and checks that every balance equals the previous balance plus credits minus debits.', rows: [['Input', 'Digital PDF, scanned PDF, JPG or PNG. Locked PDFs ask for the password once and never store it'], ['Columns', 'Date, narration, debit, credit, balance'], ['Languages', 'English, Gujarati and Hindi narrations'], ['Check', 'Running balance, row by row, with the failing row named'], ['Output', 'Excel (.xlsx), CSV or Markdown from the latest revision'], ['Status', 'Table extraction is in the first release. The balance check comes with the bank statement module']] },
    invoice: { t: 'GST invoices to checked Excel', lead: 'Vendor, GSTIN, invoice number, date, line items, tax and total, each checked before export.', rows: [['Input', 'Digital PDF, scanned PDF, photo'], ['Fields', 'Vendor, GSTIN, invoice number, date, line items, tax, total'], ['Check', 'GSTIN format and check digit. Totals equal line items plus tax'], ['Output', 'Excel (.xlsx) or CSV. Tally import files may follow later'], ['Status', 'Planned after the first release']] },
    ledger: { t: 'Audit ledger compare', lead: 'Compare your ledger with the other party’s. Entries are matched by date and amount and sorted into four lists.', rows: [['Input', 'Two ledger PDFs'], ['Result', 'Matched. Only in ledger 1. Only in ledger 2. Amount differs'], ['Safety', 'A warning appears when the two ledgers cover different periods'], ['Price', 'Free on every plan'], ['Status', 'Planned']], extra: '<div class="buckets" aria-label="Sample result"><div><p class="num big">128</p><p>Matched</p></div><div><p class="num big">6</p><p>Only in ledger 1</p></div><div><p class="num big">4</p><p>Only in ledger 2</p></div><div><p class="num big">3</p><p>Amount differs</p></div></div><p class="muted small">Sample figures to show the layout.</p>' },
    pricing: { t: 'Pricing', lead: 'Prices are set after the first customer conversations. Here is what the plans will cover.', rows: [['Free trial', '2 scans, up to 3 pages each, Google sign-in. Excel download limited to the first rows'], ['Page packs', 'Buy pages and use them any time. Planned, after the first subscribers'], ['Annual plan', 'Planned, after the first subscribers'], ['Firms', 'Contact us and we will set up your firm as its own workspace, with its own parties and history']], extra: '<a class="btn btn-primary" href="#/login">Start the free trial</a> <a class="btn" href="mailto:hello@example.com">Contact us about a firm</a>' },
    privacy: { t: 'Privacy', lead: 'What happens to your files, in plain words.', rows: [['How long', 'Files, results and search data are kept for 30 days, then deleted'], ['Encryption', 'Files are not encrypted at rest. Google Drive tokens are'], ['History off', 'Switch history off and your data is deleted after 7 days. Switch it on again within 7 days to cancel'], ['Your Drive', 'Optionally save originals and results to a LipiParse folder in your Google Drive'], ['Logs', 'Logs record who and when, never document content'], ['Delete now', 'Delete any job from History at once']] },
  };
  Object.entries(PAGES).forEach(([k, p]) => {
    $(`[data-view="${k}"]`).innerHTML = `<div class="page-wrap"><div class="pane page-head"><h1>${p.t}</h1><p class="lead">${p.lead}</p>${k === 'bank' || k === 'invoice' ? '<a class="btn btn-primary" href="#/upload">Upload a file</a>' : ''}</div><div class="pane page-facts"><table class="plain facts"><tbody>${p.rows.map((r) => `<tr><th scope="row">${r[0]}</th><td>${r[1]}</td></tr>`).join('')}</tbody></table>${p.extra || ''}</div></div>`;
  });

  /* ---------- worlds and routing ---------- */
  // Theme (colour) and mode (light or dark) are set before paint in index.html; these only sync the buttons and save changes.
  const root = document.documentElement;
  function sync() {
    $$('[data-theme-btn]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.themeBtn === root.dataset.theme)));
    $$('[data-mode-btn]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.modeBtn === root.dataset.mode)));
  }
  $$('[data-theme-btn]').forEach((b) => b.addEventListener('click', () => { root.dataset.theme = b.dataset.themeBtn; try { localStorage.setItem('lp-theme', root.dataset.theme); } catch (e) {} sync(); }));
  $$('[data-mode-btn]').forEach((b) => b.addEventListener('click', () => { root.dataset.mode = b.dataset.modeBtn; try { localStorage.setItem('lp-mode', root.dataset.mode); } catch (e) {} sync(); }));
  sync();

  const APP = ['upload', 'job', 'history'];
  function route() {
    const v = (location.hash.replace(/^#\//, '') || 'home').split('?')[0];
    const view = $(`[data-view="${v}"]`) ? v : 'home';
    $$('[data-view]').forEach((s) => { s.hidden = s.dataset.view !== view; });
    document.body.classList.toggle('in-app', APP.includes(view));
    $$('[data-nav]').forEach((a) => a.classList.toggle('on', a.dataset.nav === view));
    document.body.dataset.view = view;
    window.scrollTo(0, 0);
  }
  window.addEventListener('hashchange', route);
  renderAll(); route();
})();
