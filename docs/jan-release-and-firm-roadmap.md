# LipiParse: Jan 2027 Alpha Release & Firm Roadmap

Date: 30 December 2026.

Tracks what is **already completed** (including the first live VM deployment on 29–30 Dec 2026), what **remains for the January 2027 alpha release** (bank statement module, policy, cutover, analytics/SEO), and what is **deferred for private CA firms and later releases**.

Companion launch & strategy brief: [`docs/launch-concepts-brief.md`](launch-concepts-brief.md).  
Deployment instructions: [`deploy/DEPLOYMENT.md`](../deploy/DEPLOYMENT.md) and [`deploy/RUNBOOK.md`](../deploy/RUNBOOK.md).

---

## 1. Completed

### Backend & Product Code (on `main` at `06109ec`)
- Core API, worker, retention timer, encrypted file storage (`AES-256-GCM`), and encrypted SQLite database (`SQLCipher`), all derived from `FILE_KEY`.
- Request/body limits, upload auth-before-read, concurrent upload cap, worker retry ceiling, OCR pixel/picture/text bounds, and `doc_table` block/column/cell limits (PR #5).
- Document details & embedded pictures (`docs/superpowers/plans/2026-12-25-document-details.md`): all 10 tasks complete — details above/below the table and pictures in Excel export, details shown in result editor.
- Find and replace in the result editor; modal delete confirmation; unsaved edits preserved through expired sign-in; sign-out clears previous user's data.
- Frontend icons, self-hosted fonts, Open Graph preview (`og.png`), page titles, `noindex` on login/workspace, `terms.md`, rewritten `privacy.md`.
- PRD Q38 recorded in [`docs/ca-doc-extractor-prd-v0.5 (1).md`](ca-doc-extractor-prd-v0.5%20(1).md): OpenAnalytics / Cloudflare Web Analytics + OpenSEO selected (not yet wired).

### Built since `06109ec` (branch `feat/file-encryption`, not yet on `main` and not on the VM, which runs `06109ec`)
- **Word (.docx) upload** (`5540646`): text and tables read natively, no OCR. Not read: text inside pictures, headers, footers, text boxes and nested tables. Page count is estimated from a layout of the blocks; the original is download-only. Old `.doc`, `.docm` and locked Word files are refused. OCR of pictures inside Word stays not done.
- **Editable document details** (`6382103`): the lines above and below the transaction table can be edited, added and removed in the result editor, are saved with the rows as one new revision, and the Excel export uses the latest revision.
- **Sample runner** (`474e2c3`): `backend/ci/run_samples.py` runs the local example statements through the real reader and table module. The set is 121 example bank statements from financefileconverter.com/bank-statement-examples (third-party public examples, git-ignored in `backend/samples/`, never committed).
- **`doc_table` and reader fixes** (`07ef3b4`, `de1c4d9`, `556aaef`, `e7f9a57`): margin notes, sub-table headers, section titles, totals and opening/closing balance lines no longer become rows (they go to the details); an amount line under a dated line without figures is that line's row; a deeply nested PDF form no longer makes a page "too large" (five example statements were refused for that).
- **Result on the 121 examples** (share of rows carrying an amount; a heuristic class, not a hand check): reads cleanly 54 to 73, extra rows 45 to 28, wrong layout 17 to 15, refused 5 to 0. The five formerly refused now return tables but are not in those class counts (the run used cached reader output) and have not been classed. Barclays (47 to 30 rows, balances agree on 27 of 27 checked) and Bank of America (54 to 35 rows, about nine extra rows left), the two layouts named in `project-brief-and-storage-options.md`, improved and are not perfect.
- **January alpha limits** (`e550496`): 10 lifetime scans, 10 per IP per UTC day, 5 pages, demo export of 100 rows (were 2 scans, 3 per IP per day, 3 pages, 20 rows).
- **Firm service options** (`709f198`): [`firm-service-architecture.md`](firm-service-architecture.md).

### First Live VM Deployment (`alpha`, 29–30 Dec 2026)
- Provisioned Oracle VM (`ubuntu@129.225.76.254`, Ubuntu 26.04, Python 3.14.4, 951 MB RAM + 6 GB swap, 33 GB free disk):
  - Installed `python3-venv`, `git`, `curl`, and Caddy `v2.11.9`.
  - Opened TCP ports `80` and `443` in `iptables` (persisted via `netfilter-persistent save`).
  - Cloned `rdodiya/LipiParse` into `~/LipiParse` at `06109ec`.
  - Downloaded `eng`, `hin`, and `guj` `.traineddata` from `tesseract-ocr/tessdata_best`, verified all 3 SHA-256 checksums against `deploy/RUNBOOK.md`, and installed to `/var/lib/lipiparse/tessdata/`.
  - Generated `FILE_KEY` directly on the VM into `~/clients/alpha/core.env` (`chmod 600`); local `clients/alpha/` folder added to `.gitignore`.
  - Configured and validated `/etc/caddy/Caddyfile` (`api.lipiparse.rdodiya.online` → `127.0.0.1:8000`, `caddy validate` passed).
- Ran `deploy/install_client.sh ~/clients/alpha` successfully with all services active:
  - `lipiparse-core@alpha` (`127.0.0.1:8000`) — `ok`
  - `lipiparse-module@ocr_liteparse` (`8101`) — `ok`
  - `lipiparse-module@doc_table` (`8102`) — `ok`
  - `lipiparse-module@export_xlsx` (`8103`) — `ok`
  - `lipiparse-module@policy_demo` (`8104`) — `ok`
  - `lipiparse-module@compare_ledger` (`8105`) — `ok`
  - `lipiparse-worker@alpha` — active
  - `lipiparse-retention@alpha.timer` — active (daily at `02:15 UTC`)
- Verified live checks: `/public-config` returns `200`, evil origin returns `403 forbidden_origin`, allowed origin `https://rdodiya.github.io` returns `200`, unauthenticated `/jobs` returns `401 unauthorized`, tessdata readable by `lipiparse`.
- Idle VM memory measured: `565 MB` used / `385 MB` available (`80 MB` swap used); all 7 processes fit comfortably at idle.

---

## 2. Remaining for Jan 2027 Alpha Public Launch

### A. Bank Statement Module & Core Extraction Quality
- [ ] **Partly done:** the 2 failing bank statement layouts (Barclays, Bank of America) are improved, not fixed: Barclays 47 to 30 rows, balances agree on 27 of 27 checked; Bank of America 54 to 35 rows, about nine extra rows remain. Across the 121 example statements, 73 read cleanly, 28 have extra rows and 15 read wrong (details in section 1, "Built since"). Still open: the 15 wrong and 28 extra-row layouts, and classing the five formerly refused.
- [ ] Test and verify **real redacted scanned, Hindi, and Gujarati** bank statements (not yet tested on real samples; the 121 examples are public English-language and a few other-language statements, not real client files).
- [ ] Write **amounts as real numbers** (not text) in `export_xlsx` so totals can be summed in Excel (`docs/invoice-to-excel-analysis.md`). Unchanged: cells are still exported as text.
- [x] The browser running-balance check reads comma-formatted numbers (`2,13,530.00`, thousands grouping, CR/DR, parentheses); checked in `frontend/lib/results.ts` and its tests. Still open: a real **server-side balance / totals check** before making any verification claims publicly (the browser check is an editor hint only).
- [ ] Address known `doc_table` limits as real samples hit them:
  - Very tight column gutters merging.
  - Multiple tables in one document.
  - Footers appearing on < 60% of pages turning into rows.
  - Section headings inside multi-section statements turning into rows (fixed for tables whose first column holds dates; not for others; see `backend/modules/doc_table/README.md`, "Known limits").
  - Headerless tables losing the first row.
- [ ] Verify Excel opens exported files with images/details cleanly without any silent repair warning (`2026-12-25-document-details.md`).
- [ ] Run the VM OCR benchmark (`deploy/RUNBOOK.md` step 9) with real samples inside `MemoryMax=320M`, record pages/hour and peak RSS in `backend/modules/ocr_liteparse/context.md`, and tune `MemoryMax` values accordingly.

### B. Alpha Policy & Limits (`policy_demo`)
- [x] Update `backend/modules/policy_demo/service.py` for the January alpha launch (done: `LIFETIME_SCANS=10`, `SCANS_PER_IP_PER_DAY=10`, `MAX_PAGES=5`, `DEMO_EXPORT_MAX_ROWS=100`; was 2/3/3/20; `limits.maxPages` in core config.py also 5).
  - Suggested Jan alpha values: `LIFETIME_SCANS=10`, `SCANS_PER_IP_PER_DAY=10`, `MAX_PAGES=5`, `DEMO_EXPORT_MAX_ROWS=100` (or full export).
  - Match `limits.maxPages` and `trial` (`scans`, `pages`) in `clients/alpha/public-config.json`.
  - Revert/adjust limits after January and redeploy (note: `scans` history lives in `/var/lib/lipiparse/modules/policy_demo.db`).
- [ ] Decide retention/pruning for `policy_demo` IP/account rows (currently nothing deletes them; update `privacy.md` to match).

### C. Go-Live Cutover, Security & Operations
- [ ] **Back up `FILE_KEY`** from `~/clients/alpha/core.env` into a password manager separate from server backups.
- [ ] Add DNS `A` record: `api.lipiparse.rdodiya.online` → `129.225.76.254`.
- [ ] Open ingress TCP ports **80** and **443** in Oracle Cloud VCN Security List.
- [ ] Reload Caddy (`sudo systemctl reload caddy`) and verify `https://api.lipiparse.rdodiya.online/public-config`, `403`, `401`, and `413` (`RUNBOOK.md` §11).
- [ ] Update Google OAuth consent screen to **In production** (otherwise only test users can sign in).
- [ ] Update `frontend/public/config.json` (`apiBase` and role `contactEmail`) and GitHub Actions variable `NEXT_PUBLIC_API_ORIGIN=https://api.lipiparse.rdodiya.online`, then re-run `.github/workflows/pages.yml`.
- [ ] Put **Cloudflare (free tier)** in front of the API hostname for basic DDoS protection, bot mitigation, and rate limiting.
- [ ] Add `fail2ban` on the VM, external uptime monitoring on `https://api.lipiparse.rdodiya.online/status`, and an automated encrypted backup + tested restore for `core.db` (`+ core.db-wal`/`core.db-shm`).
- [ ] Switch `contactEmail` from personal address (`rdodiya2601@gmail.com`) to role address (`info.lipiparse@rdodiya.online` or final domain email) across `config.json`, `terms.md`, and `privacy.md`.

### D. Custom Domain, SEO, Analytics & Legal (After Domain Purchase)
- [ ] Cut over frontend to `https://lipiparse.rdodiya.online`:
  - Edit `.github/workflows/pages.yml` (`NEXT_PUBLIC_BASE_PATH` empty, `NEXT_PUBLIC_SITE_ORIGIN=https://lipiparse.rdodiya.online`).
  - Update `CORS_ORIGIN=https://lipiparse.rdodiya.online` in `clients/alpha/core.env` and restart `lipiparse-core@alpha`.
  - Update Google OAuth authorised JavaScript origin to `https://lipiparse.rdodiya.online`.
- [ ] Add **OpenAnalytics** (`every-app/open-analytics`, EveryApp/Cloudflare Workers & D1) and/or **Cloudflare Web Analytics**; in the **same commit**, update `frontend/lib/csp.ts` and `frontend/content/privacy.md` (PRD Q38).
- [ ] Set up **OpenSEO** (`every-app/open-seo` + DataForSEO API key) on EveryApp/Cloudflare or a separate machine (**not** Docker on the 951 MB VM).
- [ ] Per-bank pages: only for banks whose sample statements were actually run and read correctly; the rule, candidate list and page template are in [`launch-concepts-brief.md`](launch-concepts-brief.md#per-bank-pages-plan). Not built.
- [ ] Verify root `robots.txt` & `sitemap.xml`, register Google Search Console (Domain property) and Bing Webmaster Tools, add JSON-LD (`SoftwareApplication`, `FAQPage`, `Organization`), decide AI-crawler rules in `frontend/app/robots.ts`, and consider adding `/llms.txt`.
- [ ] Set up bot/AI-crawler traffic tracking via Cloudflare edge logs or Caddy access log parsing (`Googlebot`, `Bingbot`, `OAI-SearchBot`, `GPTBot`, `ClaudeBot`, `PerplexityBot`).
- [ ] Legal review of `frontend/content/terms.md` and `frontend/content/privacy.md` (legal entity name, postal address, governing law, data-protection rights for international/EU/UK/India users).

---

## 3. Remaining for Private CA Firms & Later Releases

### A. Private Firm Deployments & Licensing

Options, firm-wide limits, extra work, sign-in methods and firm package dimensions: [`firm-service-architecture.md`](firm-service-architecture.md). No firms page; firms get in touch directly, and nothing is built until the first conversation.
- [ ] **Firm-wide page pool** in `policy_plans` (limits are per user today; first build item when a firm signs).
- [ ] Per-firm tenant configuration (`ALLOWED_EMAIL_DOMAINS=<firm-domain>` or `ALLOWED_EMAILS`, separate `CORE_PORT`, separate `FILE_KEY`, optional `deploy/merged_modules.py` if hosting multiple clients on a small VM).
- [ ] On-prem licensing & quota control:
  - First 1–5 firms: annual contract + configured `policy_plans` YAML (no runtime dependency on your solo VM).
  - Later: offline **Ed25519-signed license token** (`{client_id, expires_at, max_pages_per_month, max_users}`) verified locally inside the firm's backend (avoids phoning home on every scan).
- [ ] Optional access-key identity module (for firms not using Google Workspace).
- [ ] Add party **rename and delete** in the UI (currently `privacy.md` asks users to email to delete a party name).

### B. Payments & Packaging
- [ ] Choose and integrate payment gateway (Paddle/Lemon Squeezy for global USD/VAT and/or Razorpay for INR/UPI) connected to `policy_plans` `POST /grant`.
- [ ] Finalize separate pricing tables for **International SaaS** (USD), **India SaaS** (INR, optional), and **Private Firm annual licenses** — see [`docs/launch-concepts-brief.md`](launch-concepts-brief.md).
- [ ] Add optional free-trial time cap and update `frontend/content/pricing.md` once real prices are live.

### C. Product & Infrastructure Expansion (Deferred)
- [ ] **Invoices (`document.invoice`):** build Option 1 or Option 2 per [`docs/invoice-to-excel-analysis.md`](invoice-to-excel-analysis.md) using real redacted invoices; update `frontend/content/invoices.md` and landing card.
- [ ] **Accounting export modules:** Tally XML / Miracle Excel (India CA demand) and QBO / OFX / QIF / Xero CSV (international demand). What competitors publicly say about Tally voucher types and ledger names, and what is still unknown, is in [`ledgerconnect-competitor-analysis.md`](ledgerconnect-competitor-analysis.md#tally-voucher-types-and-ledger-names-competitors-from-public-pages-read-30-dec-2026); confirm with a CA and a real Tally Prime import before building.
- [ ] **Batch multi-file uploads** and **Google Drive live OAuth verification** (`DRIVE_ENABLED=0` today, requires Google `drive.file` verification).
- [ ] **S3-compatible storage adapter** (Oracle Object Storage or similar) for moving beyond local disk.
- [ ] **Raise `maxFileMb` to `30`** if needed: update `public-config.json` (`30`), `OCR_MAX_FILE_MB=32`, Caddy `max_size 32MB`, `MAX_CONCURRENT_UPLOADS=1`, and `MemoryMax` on `core`/`worker` (e.g., `256M`).
- [ ] **Additional OCR languages** (code change in `ocr_liteparse/service.py` + `.traineddata` files with verified SHA-256).
- [ ] **Optional VM monitoring panel (Gocker):** install on VM **without Docker** at `GOCKER_HTTP=127.0.0.1:8081 GOCKER_HTTPS=off` (~45 MB RAM) behind WireGuard for 24/7 mobile CPU/RAM/disk charts, alerts, terminal, and file browser — without conflicting with Caddy on ports 80/443.
- [ ] **Rate limiting on locked-PDF password attempts** and general API rate limiting inside core or Caddy (complementing Cloudflare).
