# CA Document Extractor (LipiParse): PRD (v0.6, status review of 25 December 2026)

Status: a working product exists. It was installed once by hand on an Oracle VM on 29 and 30 December 2026 (alpha; see `docs/jan-release-and-firm-roadmap.md`); the public cutover is not done. Nothing here is validated with customers yet.

**v0.6 version note (25 December 2026).** This version does not rewrite the requirements; it records what was built and what was not. Every "Implemented" claim in section 0 was checked against the code, the tests, the workflows and the config in the repository, not against plans or earlier versions of this document. Text that no longer matches reality is left in place and marked **Superseded** or given a "Status 25 Dec 2026" note, so the decisions history stays readable. Section 0 (status table and what differs from this PRD) and sections 15 and 16 (new since v0.5, and open gaps) are new. The PRD's own old text, where it differs from section 0, loses.

**Update 30 December 2026.** Changes since the 25 December review, each checked against the code or a run (rows below are edited in place):
- Word `.docx` upload is read natively (text and tables, no OCR; not read: text inside pictures, headers, footers, text boxes, nested tables). The page count is estimated from a layout; the original is download-only. OCR of pictures inside Word is not done.
- The details above and below the transaction table are editable (edit, add, remove), saved with the rows as one new revision and used by the Excel export. The document-details plan is complete (section 15.4).
- Extraction quality on 121 public example statements (financefileconverter.com, git-ignored, run by `backend/ci/run_samples.py`; classed by the share of rows carrying an amount, a heuristic): reads cleanly 54 to 73, extra rows 45 to 28, wrong layout 17 to 15, refused 5 to 0 (the five formerly refused, a reader bug fixed in `e7f9a57`, now return tables but are not classed). Barclays and Bank of America improved and are not perfect.
- January alpha demo limits: 10 lifetime scans per user, 10 per IP per UTC day, 5 pages per scan, demo export of the first 100 rows (were 2, 3, 3 and 20).
- Private-firm options, firm-wide limits (not built), packages and sign-in methods: `docs/firm-service-architecture.md` (options only, nothing decided or built, no firm contacted).
- Competitor notes on Tally voucher types and ledger names: `docs/ledgerconnect-competitor-analysis.md`. Per-bank SEO plan (no per-bank page exists): `docs/launch-concepts-brief.md`, section 5B.

**Owner decisions recorded in v0.6** (they change earlier text):
- **Audience:** the product is for everyone worldwide, not only users in India. Public copy has no India-specific wording (footer: "Made with love by Indian Raj"). Gujarati, Hindi and English documents are supported; other languages are added on request through the contact form. The signed-in app still uses Indian number and date grouping and INR as the default plan currency.
- **Encryption:** the database is encrypted with SQLCipher and every stored file is encrypted, both from one `FILE_KEY`; no migration is built because the backend has not been deployed. Public copy says stored files are encrypted, and never names the algorithm or the OCR engine, and never says what is not encrypted. This supersedes the "no encryption at rest" decision (section 10.1, question 26).
- **Hosting:** frontend on github.io for now, custom domain later (manual); backend on the owner's own server; sign-in open to anyone with a Google account; open-mode file retention 720 hours (30 days).
- **No balance or totals check is claimed publicly.** The table checks are only what the code does (section 0.2).
- **Ideas compared but not built:** a GST-invoice-to-Excel comparison with gstextract.com (nothing is recorded or built from it).

## 0. Status at 25 December 2026 (new in v0.6)

Legend: **Implemented** (in the code, with tests, as described), **Partly** (what is missing is named), **In progress**, **Pending** (not built), **Dropped/Changed** (the PRD text no longer applies).

### 0.1 Status table

| Area | Item (PRD section) | Status | What is true now |
|---|---|---|---|
| Core | Shared multi-tenant core, `client_id` on every query, cross-tenant tests, round-robin queue (8.3, 8.5, Task 2) | Implemented | `backend/core/`; tests `test_tenancy.py`, `test_demo_scope.py`. In open mode each user is also scoped to their own jobs, parties and templates |
| Core | Module contract `ca-extract/1`, OpenAPI files, language-neutral contract suite, error shape, layering CI (8.2, Task 1) | Implemented | Kinds: `ocr`, `document`, `export`, `policy`, `compare`. `contracts/`, `ci/check_layering.py`, `.github/workflows/backend.yml` runs them. No `identity` kind |
| Core | Pipeline and worker, one job at a time, retry only `retryable` (Task 3) | Implemented | Worker also fails jobs left `running` at start and releases policy holds |
| Core | Registry, `/status`, `modules.yaml` per client (8.3, 8.5) | Implemented | A module with another `contract_version` is refused; a down policy module denies |
| Identity | Google ID-token sign-in, allow-list (8.3, Task 8) | Partly | Verified in code with fake Google certificates; never tried end to end with real Google. Open mode `ALLOWED_EMAIL_DOMAINS=*` added |
| Identity | Private-client expiring, revocable access key (8.5.1) | Pending | Not built; only Google sign-in and a fixed allow-list |
| Policy | Free-demo limits (5, Task 8) | Partly | `policy_demo`: 10 lifetime scans per user, 5 pages per scan, 10 scans per IP per UTC day (January alpha values; were 2, 3 and 3). The export cap is a placeholder (`DEMO_EXPORT_MAX_ROWS`, default 100; was 20) with a watermark. Demo retention changed from 24 hours to 720 hours (see 5 and 10.1) |
| Policy | Page-capped trial, page packs, annual plan (2.2, Task 16) | Partly | `policy_plans` enforces a page cap, packs and an annual plan from a YAML file; an operator grants packs. No payment, no price set, no trial time cap |
| Reading | OCR with LiteParse (7, 8, Task 4) | Implemented | PDF text layer plus bundled Tesseract (English, Hindi, Gujarati); 20 MB and 50 pages per file |
| Reading | OCRia-nano-1.5 as the engine (8, 9) | Dropped/Changed | Supported by the adapter but not pulled; Tesseract is the default until the model licence is settled. Written answer from LlamaIndex still outstanding (question 4) |
| Documents | Generic table to rows and columns (4, Task 5) | Implemented | `doc_table`: geometry only, text verbatim, one row per transaction, wrapped descriptions joined |
| Documents | Table checks (4, Task 5) | Partly | Only `empty_table`, `ragged_row`, `blank_row`. See section 0.2 |
| Documents | Bank statement type with running-balance check (4) | Pending | Not built as a server document module. The editor runs a browser-side running-balance check only when columns are named debit, credit and balance. Its number reader handles lakh and thousands grouping (`2,13,530.00`), currency symbols, CR/DR and parentheses (checked 30 Dec 2026 in `frontend/lib/results.ts`), and it stays silent when unsure; it is an editor hint, not a verification |
| Documents | GST invoice with GSTIN and totals checks; investment statement (4) | Pending | Not built. The site lists invoices and investment statements as planned |
| Documents | Details outside the table, and images (new, section 15) | Implemented | Plan `2026-12-25-document-details.md`: all 10 tasks done. The details are shown above and below the grid, editable (edit, add, remove) and saved with the rows as one revision, and the Excel file carries them and the bank's pictures. Open check: that Excel opens such a file with no silent repair prompt |
| Input | PDF, JPG, PNG, TIFF | Implemented | Upload box and core accept these |
| Input | Doc to Excel from Word `.docx` (4, question 11) | Implemented | Word `.docx` is read natively by `ocr_liteparse` (python-docx, no OCR): body text and table cells become positioned blocks, so the table module finds the transaction table. Not read: text inside pictures (no OCR for Word), headers, footers, text boxes, content controls, nested tables, comments, tracked-change history. The page count is estimated from a layout of the blocks. The original is download-only (no Word preview). Old `.doc`, macro-enabled `.docm` and locked Word files are refused (`415 unsupported_type`). The earlier `docx-preview` renderer stays removed |
| Input | Password-protected PDFs (2.2, Task 13) | Implemented | Opened at upload with `pypdf` (not qpdf or pikepdf); password in memory only, never stored or logged (tested). Not tried with real bank PDFs |
| Output | Excel, CSV, Markdown from the latest revision (4, Task 6) | Implemented | `export_xlsx`: text-exact cells, formula-injection guard, UTF-8 BOM CSV, trial row cap and watermark. Markdown is the extracted table as a Markdown table, not free text |
| Output | PDF to Markdown as free-text conversion (4) | Partly | Only the table is exported to Markdown |
| Output | Tally XML or Excel export (2.2) | Pending | Not built (it was "later"). A Tally XML *file* the user imports is different from posting into Tally, which stays out of scope. Competitor facts and what is unknown about voucher types and ledger names: `docs/ledgerconnect-competitor-analysis.md` (a proposal only, nothing decided) |
| Workspace | Preview, editable grid, revisions, stale-edit check, restore original (4.1, Task 11) | Implemented | Frontend plus `PATCH /jobs/{id}/result` with `base_revision`; revision 1 never overwritten; labelled "edited by you" |
| Workspace | Preview libraries and grid (4.1, 4.1.1) | Dropped/Changed | Native viewers and a plain editable table were built instead of Open File Viewer, PDF.js, `docx-preview`, AG Grid or Univer (section 0.3) |
| Workspace | Search in the open file and across history (4.1) | Implemented | SQLite FTS5 index, Gujarati and Hindi words kept whole; PDF text-layer search is not available because the PDF is shown in the browser's own viewer |
| Workspace | History screen, delete at once, keep-history switch with 7-day grace (10.1, Task 10) | Implemented | `history.py`, `retention.py`, nightly timer unit |
| Workspace | Parties (2.2, Task 13) | Implemented | List and create only; no rename or delete |
| Workspace | Saved templates (2.2, Task 14) | Implemented | Saved column mapping per party or none, applied before checks. The screen is off unless the service lists it |
| Workspace | Audit Ledger compare (2.2, Task 15) | Implemented | `compare_ledger` and `POST /compare`; four lists; the period warning only fires when a document module supplies periods, which the generic table module does not. Screen off unless listed |
| Workspace | Google Drive save (10.1, Task 12) | Partly | Built (PKCE, `drive.file` scope, encrypted refresh token, background upload with 3 attempts, disconnect). Real Google OAuth and Drive calls were never run; party sub-folders are not built; Drive is off by default |
| Storage | Lossless compression and storage adapter (10.1, Task 10) | Partly | gzip then encryption through `storage.py`; only the local adapter exists, no S3 adapter |
| Storage | Retention: 30 days, 24 hours for demo (5, 10.1) | Dropped/Changed | Every tenant 30 days; open-mode demo files now 720 hours (committed; the code default is 720) |
| Security | Encryption at rest (10.1, question 26) | Dropped/Changed | Now built: files AES-256-GCM, `core.db` SQLCipher, both from `FILE_KEY`; Drive tokens separately under `DRIVE_TOKEN_KEY` |
| Security | HTTPS, per-user access, no content in logs, audit log without content (10) | Implemented | One allowed CORS origin, security headers and zstd/gzip in `deploy/Caddyfile` (the Caddyfile has never been through `caddy validate`) |
| Security | Encrypted backups of the database (10) | Pending | The rule exists in the runbook; no backup script, schedule or tested restore |
| Frontend | Hosted on GitHub Pages, runtime config (8.4, Task 7) | Partly | Next.js static export; `pages.yml` builds, tests, checks and deploys; the base path is hard-coded to the repository name, and the production API address still has to be set. Not confirmed live |
| Frontend | Landing, SEO content pages, privacy page, sitemap (2.2) | Partly | Landing with a step-by-step walkthrough, content pages, privacy, pricing, `robots.txt`, sitemap. No per-bank pages (a plan is in `docs/launch-concepts-brief.md`), no how-to videos, no structured data; an icon set and a social image (`og.png`) now exist |
| Frontend | Contact form for firms (6) | Implemented | Opens an email (`mailto:`); there is no server endpoint |
| Frontend | Plans screen (Task 16) | Implemented | Shows prices and the user's balance only from the service's config; no buy button |
| Deploy | Per-client bundle, installer, systemd units, Caddy (8.5, Task 9) | Partly | Written and checked locally on Windows; run once on an Oracle VM on 29 and 30 December 2026 (alpha; services came up and the live checks passed, per the roadmap), public cutover not done. `deploy/RUNBOOK.md` lists what is unverified; `deploy/DEPLOYMENT.md` is the owner's guide |
| Deploy | Benchmark on the 1 GB VM (step 0, questions 3, 7, 9, 17) | Pending | Only a laptop run: about 0.6 s per page, 166 MB peak; no OCR benchmark on the VM yet |
| Deploy | Rate limiting, monitoring, alerts, uptime check | Pending | Not built (section 16) |
| Business | Razorpay and billing (6, step 7) | Pending | Not built |
| Business | Referral, partner API, phone support (2.2) | Pending | "Later" rows stay later |
| Quality | 95% of bank rows pass the balance check (11) | Pending | Not measurable: there is no server balance check. Of 121 public example statements, 73 read cleanly, 28 have extra rows and 15 read wrong (share of rows carrying an amount; a heuristic, not a hand check); Barclays and Bank of America improved but keep extra rows; the five formerly refused now read and are not classed |

### 0.2 What the checks really do (differs from section 4)

Section 4 promises a running-balance check, a GSTIN check (format and check digit) and totals checks. The code has none of these on the server. `doc_table` `POST /validate` reports exactly three rules on every call:

| Rule | Passes when | Fails on |
|---|---|---|
| `empty_table` | The table has at least one row | No rows were found |
| `ragged_row` | Every row has exactly the header's cells | A row with a missing cell or a cell that belongs to no column |
| `blank_row` | No row is blank | A row where every cell is empty |

The module returns text exactly as printed, with no number parsing, so it cannot add amounts. Checks are recomputed by the core from the latest rows at every edit. The editor shows these server checks. It also contains a separate running-balance check (previous balance minus debit plus credit) that runs in the browser only when the columns are named `debit`, `credit` and `balance`; it infers the opening balance from row 1 (the first row in time order is not checked), and its number reader handles thousands and lakh grouping, currency symbols, CR/DR suffixes and parentheses and skips any row it cannot read with certainty (updated 30 Dec 2026; the 25 Dec text said it read `2,13,530.00` as 0, which is no longer true). No public page may claim a balance, GSTIN or totals check. A bank, GST or investment `document` module that adds such rules is still the plan (section 4, "later layer").

### 0.3 Where reality differs from this PRD

| PRD says | What the code does |
|---|---|
| Frontend is a static **Nuxt** `generate` build (8, 8.4, Task 7, 4.1.1) | **Next.js 16** static export (React 19, TypeScript, Tailwind 4). Nuxt was never used |
| `config.json` holds the API URL, enabled types, branding and screens (8.4) | `config.json` holds only `apiBase` and the contact address; everything else comes from `GET /public-config` at run time |
| Preview with Open File Viewer, PDF.js, `docx-preview`, `markdown-it`; grid with AG Grid or Univer (4.1, 4.1.1) | Native rendering: PDF in the browser's viewer in an iframe, images in `<img>`, CSV with `papaparse`, Markdown and text in a `<pre>`; `.xlsx` is download only. The grid is a plain table with an input per cell. The Open File Viewer packages were checked and not added (about 25 unvetted dependencies) |
| Word `.docx` input and preview (4, 4.1) | Input is supported since 30 Dec 2026 (read natively, no OCR, original download-only); the preview stays removed after a link-injection risk in the preview renderer |
| Locked PDFs opened with `qpdf` or `pikepdf` (2.2) | `pypdf` with `cryptography`, in memory |
| Oracle VM, `/home/ubuntu/ai-agents/<project>`, cron with `flock` (7, 8) | The installer targets a small Linux VM of the owner's choosing: code in `/opt/lipiparse`, systemd units and a retention timer with `flock`. The 1 GB sizing guide still applies |
| Free demo files deleted after 24 hours (5) | 720 hours in open mode; every other tenant 30 days |
| "No encryption at rest" (10.1, question 26) | Files AES-256-GCM and `core.db` SQLCipher |
| LiteParse with OCRia-nano-1.5 (8) | LiteParse with Tesseract; OCRia-nano is opt-in |
| "Individual consumers" not targeted (3) | Everyone worldwide is the audience |
| India-first wording, price and examples (1, 6) | Public copy is neutral; INR and Indian grouping remain only in the signed-in app |
| Drive sub-folders per party (10.1, Task 13) | Drive uses one `LipiParse/` folder; no party sub-folders |
| Contact form for firms (6) | A `mailto:` link; no server endpoint |
| Compression: Caddy `encode zstd gzip` (10.1) | In `deploy/Caddyfile`; never validated on a running Caddy |

### 0.4 Task status for the build plan (section 12.1)

| Task | Status | Note |
|---|---|---|
| 1 Contracts and contract tests | Implemented | Plus a `compare` kind; broken-stub tests prove the suite fails when it should |
| 2 Core skeleton | Implemented | |
| 3 Pipeline runner and worker | Implemented | |
| 4 First OCR module | Implemented | Tesseract; laptop benchmark in `ocr_liteparse/context.md`; VM run pending |
| 5 First document module | Partly | Generic table module with three checks; the bank-statement module with the balance rule was not built |
| 6 Export module | Implemented | Also `md`; limits and watermark as options |
| 7 Frontend on GitHub Pages | Partly | Built and tested; the production API address and the live deploy are not confirmed |
| 8 Identity, demo limits, retention | Implemented | Google verification tested with fakes only |
| 9 Per-client bundle | Partly | Checked locally; installed once on a VM on 29 and 30 December 2026 (one client, `alpha`); a second client was never installed |
| 10 History, retention, settings | Implemented | Local storage only, no S3 adapter |
| 11 Preview, edit, search screen | Implemented | Native viewers, see 0.3 |
| 12 Google Drive save | Partly | See 0.1 |
| 13 Parties and password PDFs | Implemented | Drive party sub-folders not built |
| 14 Saved templates | Implemented | |
| 15 Audit Ledger compare | Implemented | |
| 16 Page-capped trial, packs, annual plan | Partly | No payment, no prices, no time cap |

Test evidence on 25 December 2026: the frontend unit and component suite ran green (202 tests in 26 files); the backend suite was collected (895 tests by default, 112 deselected) but not run for this review. On 30 December 2026 the frontend suite ran green again (281 tests in 29 files) and the backend collection gave 1,066 tests by default (112 deselected, 1,178 in all); the backend suite was not run for this update.

v0.5 changes: added a LedgerConnect competitor section (2.1), a competitor risk (13), and open questions 19 to 21 on paid-user data retention, Google Drive connection and the competitor.

v0.5 addendum: the product is now **preview, edit, search, then export** instead of direct PDF to Excel (section 4.1); files and results are kept compressed on the VM for 30 days with a history screen, a user setting to switch history off (files deleted at the next day's job run) and an optional Google Drive default folder (section 10.1); product name ideas (section 1.1); features worth borrowing from LedgerConnect (section 2.2); tasks 10 to 12 (section 12.1); open questions 22 to 29.

v0.5 addendum 2 (answers to questions 22 to 29): viewer and editor research (section 4.1.1); Drive upload runs in the background at export time (section 10.1); 7-day grace when history is switched off, lossless compression for stored files and responses, no encryption at rest, and a storage adapter so files can move to Oracle or other S3-compatible cloud storage (section 10.1); product name **LipiParse** (section 1.1); every "Adopt" feature from section 2.2 is in this version (tasks 13 to 16); decisions list and new open questions 30 to 35 at the end of section 14.

v0.4 changes: first release is three conversions (PDF to Excel, Doc to Excel, PDF to Markdown); self-serve subscription first, contact form for firms as tenants, private/on-premises later with the same modules; development starts locally, VM deployment later; accountants agreed to share PDFs. See sections 4, 6 and 14.

v0.3 changes: one shared multi-tenant core on the 1 GB VM (scale the VM, then consider client-side deployment later); private-client access key is an expiring, revocable service-access key, built later as an `identity` module (section 8.5.1).

v0.2 changes: frontend moves to GitHub Pages; backend is split into replaceable modules behind one HTTP contract; a business-model-independent **core** is added; per-client deployment is a config bundle. See sections 6.1, 8 and 8.1 to 8.7, and the module build plan in section 12.1.

## 1. One-line summary

A web service that turns GST invoices, bank statements and investment/holding statements into checked Excel/CSV (and Tally import files later), for chartered accountants and finance teams in India. OCRia-nano-1.5 does the text reading; the paid value is validation, review and export.

> **Status 25 Dec 2026 (v0.6):** the audience is now everyone worldwide, not only India (see the v0.6 note and section 3). What exists is review and export of one document type, a table such as a bank statement, read with Tesseract by default; the validation promised here is only three generic table checks (section 0.2). Tally import files are not built.

### 1.1 Product name (decided: **LipiParse**; domain and trademark not yet checked)

**Decision:** the product is called **LipiParse**. "Lipi" (लिपि) means script or writing, "parse" says what it does to documents, and it suits Gujarati and Hindi documents. The Google Drive folder is `LipiParse/` (section 10.1). Still to do: check the .in/.com domains and the Indian trademark register, and confirm no clash with an existing product.

The earlier shortlist, kept for reference:

| Name | Why it could work | Watch out for |
|---|---|---|
| **Lekha** (लेखा, "accounts / record") | Short, Indian, means accounts, memorable for CAs | Common word; many existing uses, check domain and trademark |
| **LekhaDesk** | Adds "desk" (workspace for review and edit) | Longer |
| **Dastavez** (दस्तावेज़, "document") | Says "document" in Hindi, distinctive | Harder to spell for some users |
| **SheetReady** | Says the outcome (a ready spreadsheet), easy to type | Generic English; weak Indian identity |
| **PageToLedger** | Says input and output | Close to LedgerConnect's "Ledger" naming; may confuse |
| **Khata Kit** | "Khata" (ledger book) is familiar to Indian accountants | "Khata" is used by many apps |
| **ReviewSheet** | Matches the review-then-export promise | Generic |
| **Tabular** | One word, says "tables" | Likely taken; the English word is common |

(My earlier recommendation was Lekha; replaced by your choice, LipiParse.)

## 2. Problem (to be confirmed in interviews)

Accountants re-type or fix data from scanned or PDF documents. Free converters exist, so "convert to Excel" alone is not enough. A gap may exist for poor scans, phone photos, Gujarati/Hindi documents, and outputs that are checked rather than guessed.

### 2.1 Competitor: LedgerConnect (ledgerconnect.in), checked December 2026

Facts below come from the company's own home page and are self-reported; verify on its pricing page and with its users.

- Offices in Rajkot and Ahmedabad (Gujarat), so it competes in the same region and with the same type of customer (CA firms using Tally or Miracle).
- Covers bank statements (digital PDF, scanned PDF, images, passbook photos), ecommerce reports, sales and purchase invoices, and GSTR-2A/2B import, with a review screen and automated balance checks before export or posting.
- Posts to Tally Prime through its own Tally Connector, exports Tally XML, and supports Miracle; also offers Recon AI ledger suggestions, Audit Ledger, CMA data, PDF tools and an API for partners.
- States 8,435+ customers, 125,037+ bank pages parsed, ISO 27001:2022 and ISO 9001:2015 certificates, and Indian hosting (per a customer review quoted on the site).
- Pricing shown in the site banner: about ₹4,000 for one year or ₹10,800 for three years, described as unlimited access, with a 7-day free trial. The site's demo account allows 15 pages and 2 upload jobs, with downloads blocked.

**Detailed analysis (features, business model, journey, what to verify in the demo): see [`ledgerconnect-competitor-analysis.md`](ledgerconnect-competitor-analysis.md).** Note: the "Try Demo Account" button was refused for an automated browser ("Captcha score too low"), so that file is based on their public pages; the logged-in product still has to be seen by a person. Updated figures and prices there: 8,443+ customers, 125,093+ bank pages, 25-page free trial, ₹4,000/year unlimited plan (excl. GST), page packs from ₹250 per 500 pages.

What this means: it is a direct competitor, not a near-miss. A plain "PDF/Doc to Excel" product competes with an established, cheap, certified product that already posts to Tally. The differentiator question (section 14, question 13 and 21) has to be answered before building.

### 2.2 Features worth borrowing from LedgerConnect (analysis)

Source: `ledgerconnect-competitor-analysis.md`. Each row is judged on value to our users, effort on a 1 GB VM with no local models beyond OCRia (section 7), and fit with the preview/edit/export product.

| Feature (their version) | Value | Effort | Verdict |
|---|---|---|---|
| **Review grid before export** (nothing posts until approved) | High: it is their trust story | Low, already our core (section 4.1) | **Adopt, v1** |
| **Parties / client workspaces** (one workspace per client, each file a job under it) | High for CA firms, who work per client | Low to medium: a `party` field on jobs, folders in history and Drive | **Adopt, v1** |
| **Job history per file** | High | Low, in section 10.1 | **Adopt, v1** |
| **Password-protected PDFs** (user enters the password) | High: bank PDFs are often locked | Low to medium (open with `qpdf` or `pikepdf`, never store the password) | **Adopt, v1** |
| **Saved templates / rules** (their "narration contains X goes to ledger Y"; ours: saved column mapping and header fixes per client or per bank layout) | High for repeat monthly work | Medium; no AI needed | **Adopt, v1.1** |
| **Audit Ledger** (compare two ledger PDFs by date and amount; buckets: matched, only in one, amount differs) | Medium to high; they give it free as a hook | Medium; pure code, no AI | **Adopt as free hook, v1.2** |
| **Trial with a page cap** (25 pages, not only a time cap) | Medium: fits our page-based quotas | Low (policy module) | **Adopt** |
| **Page packs plus annual plan** | Medium | Low once billing exists | **Adopt, after first subscribers** |
| **Per-bank / per-use SEO pages, how-to videos** | High for self-serve acquisition | Low, content work only | **Adopt, ongoing** |
| **Referral program, partner/distributor program** | Medium | Low to medium | Later |
| **Support by phone, Meet, AnyDesk** | Medium | Costs time, not code | Offer to firms from the contact form only |
| **API for partners** | Medium | Low: our module contract and core endpoints already exist | Later |
| **Recon AI** (ledger suggestions from narrations) | High for them | High: needs an AI model, which section 7 excludes | **Defer** |
| **Tally Connector / Tally XML / Miracle Excel** | High for Tally/Miracle users | Connector: high (Windows app). XML/Excel export: low to medium as an `export` module | XML/Excel export later; **skip the Connector** |
| **Ecommerce settlement converters** (10+ marketplaces) | Niche | High (many layouts) | **Skip** |
| **GSTR-2A/2B import** | Medium | Medium | Later, after the validated document types |

What does not copy over: their moat is the accounting last mile (ledger mapping and posting) and certifications. Our reason to exist has to be somewhere else (section 14, question 13).

**Decision (v0.5 addendum 2): every row marked Adopt (including "Adopt, v1", "Adopt, v1.1", "Adopt as free hook, v1.2", "Adopt, after first subscribers", "Adopt, ongoing") is in this version.** That is: review grid, parties/client workspaces, job history, password-protected PDFs, saved templates, Audit Ledger compare, page-capped trial, page packs plus annual plan, and SEO pages and how-to videos. "Later", "Defer" and "Skip" rows stay out. The build tasks are 10 to 16 in section 12.1; the order inside this version stays as the v-numbers above (v1 first, then templates, then audit ledger compare, then packs).

> **Status 25 Dec 2026 (v0.6): the Adopt rows.** Review grid **Implemented**; parties and job history **Implemented**; password-protected PDFs **Implemented**; saved templates **Implemented** (screen off by default); Audit Ledger compare **Implemented** (screen off by default); page-capped trial **Implemented** as a policy module; page packs and annual plan **Partly** (module built, operator-granted, no payment or prices); SEO pages **Partly** (a handful of content pages, no per-bank pages; the per-bank rule and plan is in `docs/launch-concepts-brief.md`, a bank gets a page only after its statements were run and read correctly); how-to videos **Pending**. "Later", "Defer" and "Skip" rows stayed out: no Tally export, no partner API, no Recon AI, no ecommerce converters, no GSTR import.

## 3. Users

- Primary: CA firms and bookkeepers handling monthly client documents.
- Secondary: small business finance teams.
- ~~Not targeted: individual consumers, developers wanting an OCR API.~~ **Superseded (owner, 19 Dec 2026 and 25 Dec 2026):** ordinary individual users are now users, and the product is for everyone worldwide. Developers wanting an OCR API are still not targeted (the public "upload any file, get text" service stays out of scope, section 9).
- Languages: Gujarati, Hindi and English documents are supported; another language is added on request through the contact form (a code change plus language data in the OCR module). Public copy has no India-specific wording.
- Sign-in is open to anyone with a Google account in open mode; a private firm can instead be limited to a Workspace domain or listed addresses. How to serve a private firm (three options), firm-wide limits (not built), packages and sign-in methods: `docs/firm-service-architecture.md` (options only).

## 4. Scope

### In scope (v1)
| Document | Output | Built-in check |
|---|---|---|
| Bank statement | Rows: date, narration, debit, credit, balance | Each balance equals previous balance plus credits minus debits |
| GST invoice | Vendor, GSTIN, invoice no., date, line items, tax, total | GSTIN format and check digit; totals equal line items plus tax |
| Investment / holding statement | Holdings: instrument, quantity, price, value | Quantity times price equals value; totals add up |

Start with one or two of these in depth, not all three at once (see section 12).

> **Status 25 Dec 2026 (v0.6): Partly, and the checks column above is not what the code does.** Only the generic table exists: bank-statement-style tables are read into rows, but the balance rule above is **not implemented on the server**. The GSTIN and totals rules, and the whole GST invoice and investment statement types, are **Pending**. The server's checks are `empty_table`, `ragged_row` and `blank_row` only (section 0.2). The "Rows" column is only partly met too: columns are whatever the document's header says, not a fixed date, narration, debit, credit, balance set. Accordingly the public site lists bank statements as "First release" and invoices and investment statements as "Planned", and claims no balance, GSTIN or totals check.

**v0.4 first release (decided):** three conversions, offered self-serve:

| Conversion | Output | Module work |
|---|---|---|
| PDF to Excel | `.xlsx` with tables extracted | `ocr` + a generic table `document` module + `export` (`xlsx`) |
| Doc to Excel | `.xlsx` | same pipeline; input type to confirm (Word `.docx`, or scanned documents/images; see section 14, question 11) |
| PDF to Markdown | `.md` | `ocr` + `export` with a new `md` format |

> **Status 25 Dec 2026 (v0.6):** PDF to Excel is **Implemented** (a table, with scans and photos read by OCR). Doc to Excel from Word `.docx` was **Dropped/Changed** on 25 Dec (Word input removed, scans and photos accepted); since 30 Dec 2026 it is **Implemented** again: a `.docx` is read natively, text and tables only, no OCR (question 11: both are accepted). PDF to Markdown is **Partly**: the extracted table is exported as a Markdown table, not the document's free text. The licence answer from LlamaIndex is still outstanding; Tesseract is the default engine, which is the fallback this paragraph proposes.

The validated bank / GST / investment types (table above) become a later layer on the same pipeline, as `document` modules that add checks. Risk: free converters already do plain conversion (section 2), and "PDF to Markdown" is a plain "file in, text out" service, which section 9 and the out-of-scope list flag as a licence conflict. Get LlamaIndex's written answer before charging for it, or put Tesseract behind the `ocr` contract for these.

### 4.1 Preview, edit, search, then export (v0.5 change)

**Decision:** the product is no longer "upload, get an Excel". It is a workspace: the user uploads a file, **previews** it, sees the extracted data in an **editable grid**, **searches** it, fixes mistakes, and only then **exports**. This is the review-before-export idea that LedgerConnect uses as its trust story, and it directly answers the accuracy risk (section 13): the user can fix what OCR got wrong.

Flow: upload, then job runs, then the result opens in a split view (original on the left, extracted data on the right), then edit and search, then export (`xlsx`, `csv`, `md`; later `tally`).

> **Status 25 Dec 2026 (v0.6): Implemented**, with the changes in the tables below. Upload, job, split view (original left, extracted data right) with an Editor-only toggle, edit, search, export (`xlsx`, `csv`, `md`; `tally` is not built) all work against the real core and the mock core. The endpoints named at the end of this section exist as written, plus `GET /jobs/{id}/export`.

**Preview of any file type.** Preview runs in the browser, so the VM does not render anything and stays within 1 GB. First-choice viewer and the research behind it are in section 4.1.1. Per-type fallback candidates, to be confirmed for licence and size before adoption:

| File type | Candidate library (open source) | Notes |
|---|---|---|
| PDF | PDF.js (Mozilla, Apache-2.0) | Text layer gives in-document search |
| Images (JPG, PNG) | Native `<img>` | Zoom and pan via a small component or CSS |
| Word `.docx` | `docx-preview` (MIT) or `mammoth.js` (BSD-2) | Fidelity is partial; fine for review |
| Excel `.xlsx`, CSV | The same grid as the result view, fed by the server-parsed rows | Avoids a second spreadsheet engine |
| Markdown, text | `markdown-it` (MIT) for rendered view | Source view in a plain text area |
| Anything else (for example `.pages`, `.odt`) | No preview | Download only, stated clearly in the screen |

"Any file type" therefore means: every type in the table, and a clear "no preview, download only" for the rest. This is a deliberate limit, not an oversight.

> **Status 25 Dec 2026 (v0.6): Dropped/Changed.** The candidate libraries above were not used. What shipped: PDF in the browser's own viewer (an iframe, so no PDF.js text layer and no in-PDF search), JPG and PNG as images (a TIFF upload has no preview and is download only), CSV as a read-only table through `papaparse` (first 500 rows), Markdown and text as plain text (never parsed as HTML), `.xlsx` and anything else "No preview, download only". Word `.docx` preview was removed together with Word input; Word input came back on 30 Dec 2026 without a preview (a `.docx` is a download-only card). Selecting a row highlights the matching line in text and CSV previews; a PDF or image cannot be searched, so there the row is only selected in the grid.

**Editable data grid.** Candidate: AG Grid Community (MIT) or Tabulator (MIT), both with cell editing, filtering and quick search. Avoid grids whose free licence forbids commercial use. The edits are saved as a new **revision** of the job result, so the original OCR output is never overwritten and the user can undo to it. *(Status 25 Dec 2026: Implemented, but as a plain editable table, not AG Grid or Tabulator: AG Grid Community was checked and judged a large dependency for 10 to 500 rows. Tab moves, Enter commits, Escape abandons; a changed cell stays tinted until saved; restore original saves revision 1 as a new revision; two tabs get a stale-revision prompt.)*

**Search.**
- In the open file: grid quick-search plus the PDF text layer.
- Across history: a server-side full-text index (SQLite FTS5) over each job's extracted text, scoped by `client_id` and user. **The index holds document content, so it is deleted with the file** (section 10.1) and is never written to logs.

**Module-contract impact (section 8.2).** None for modules: preview and edit are frontend and core features. The core gains endpoints: `GET /jobs` (history), `GET /jobs/{id}/file`, `GET /jobs/{id}/result`, `PATCH /jobs/{id}/result` (new revision, with `base_revision` to reject stale edits), `GET /search?q=`, and `PUT /me/settings`. `export` now renders from the latest revision.

**Risks.** Browser memory on very large PDFs (cap page count per file); partial `.docx` fidelity; two tabs editing the same job (reject with the revision check); users trusting an edited result as OCR output (label revisions as "edited by you").

### 4.1.1 Viewer and editor research (v0.5 addendum 2)

Checked on 19 December 2026 from the projects' own pages. The question was: which open-source library can **preserve the file's content and format** and also let the user **edit**?

| Option | What it is | Licence (as stated) | Edits? | Fit |
|---|---|---|---|---|
| **Open File Viewer** (`xushanpei/open-file-viewer`, npm `@open-file-viewer/*`) | Framework-agnostic preview SDK: PDF, Office, images, audio/video, archives, email, drawings, CAD, 3D, GIS, code; plugin per format; Vue and React wrappers; a `lite` entry for image and PDF only | MIT (badge on the repository) | **No, preview only** | **First choice for preview.** MIT, Vue support (our frontend is Nuxt), tree-shakeable plugins |
| **File Viewer** (`doc.file-viewer.app`, `@file-viewer/web-full`) | Preview SDK, 306 registered extensions (256 stable, 50 experimental), 47 preview pipelines; runs fully in the browser, no conversion server, self-hostable workers, WASM and fonts | **Not stated on the pages I could read** (the npm page was blocked) | **No, preview only** | Strong second option and the broadest format coverage; **do not adopt until its licence is confirmed** |
| **Univer** (`dream-num/univer`) | Sheets and Docs editing engine with formulas | Core packages Apache-2.0; commercial SDK plugins and server SDK licensed separately ("freemium" with watermarks) | **Yes**, spreadsheet and document editing | Good candidate for the edit grid; **check whether xlsx import/export is in the free part** (it may be a commercial module) |
| **FortuneSheet** (`ruilisi/fortune-sheet`) | Drop-in JavaScript spreadsheet | MIT | **Yes**, spreadsheet | Simple editable grid if Univer's free part is too limited; xlsx import needs a separate package |
| **SuperDoc** (`Harbour-Enterprises/SuperDoc`) | DOCX editor that edits Word structures directly (tracked changes, comments, tables, headers kept; no HTML round-trip) | **AGPL-3.0**, with a commercial licence for proprietary use | **Yes**, true DOCX editing | Best fidelity for Word files, but AGPL (or a paid licence) means legal review before use |
| **ONLYOFFICE Docs** | Full self-hosted office suite (Word, Excel, PowerPoint editing) | AGPL-3.0; the free edition is recommended for up to about 20 users | **Yes**, full | **Too heavy for the 1 GB VM**, and AGPL; keep for a later larger server only |
| **AG Grid Community / Tabulator** | Editable data grids (already in section 4.1) | MIT | **Yes**, for extracted tables | Best fit for editing the **extracted data** |

**Reading of the research**
1. **Preview and edit are two different jobs and no single free library does both well.** The viewers above (Open File Viewer, File Viewer) preserve the original file visually but do not edit.
2. **What users actually need to edit is the extracted data,** not the original PDF. That is a grid problem: AG Grid Community or Tabulator (MIT), or Univer/FortuneSheet if spreadsheet features (formulas) are wanted. The original stays untouched and viewable next to it.
3. **Editing the original file while preserving its format:** possible for `.docx` (SuperDoc, but AGPL) and spreadsheets (Univer, FortuneSheet). **PDF has no good open-source in-browser editor that preserves content**; PDF.js supports annotations, not text edits. So: PDFs and images are view-only; the user edits the extracted result.
4. **Chosen for this version:** Open File Viewer (MIT) for preview, AG Grid Community or Tabulator for editing extracted data. DOCX editing and spreadsheet-file editing wait for the licence answers in questions 30 to 32.

> **Status 25 Dec 2026 (v0.6): Superseded by what was built.** Open File Viewer was inspected and not adopted (its MIT packages pull in about 25 runtime dependencies, such as three, mermaid and leaflet, whose licences were not vetted). Preview is native (section 4.1 status note) and editing is a plain table. Points 1 to 3 of the reading still hold: preview and edit are separate jobs, users edit the extracted data, PDFs and images are view-only. Questions 30 to 32 were not needed.

### Out of scope (v1)
- Public "upload any file, get text" OCR site or OCR API (this conflicts with the model licence, see section 9).
- Handwriting, charts, and unsupported languages until tested.
- Direct Tally/accounting software integration (later).

## 5. Free demo rules

- Sign in with Google (email login), because IP alone is unreliable: many Indian mobile and office networks share one IP.
- 2 free scans per account, lifetime, up to 3 pages each. *(30 Dec 2026: the January alpha uses 10 lifetime scans, up to 5 pages each.)*
- A soft limit of 3 demo scans per IP per day to slow multi-account abuse. *(January alpha: 10 per IP per UTC day.)*
- The demo shows the full on-screen result with the validation checks, but the Excel download is watermarked or limited to the first rows. The paid plan removes this.
- Demo files are deleted after 24 hours.

> **Status 25 Dec 2026 (v0.6): Partly.** Implemented in `policy_demo`: 2 lifetime scans per account, 3 pages per scan, 3 scans per IP per UTC day (the core reads the client address only from a trusted proxy header), full on-screen result, and an export capped at the first rows with a watermark (the cap, `DEMO_EXPORT_MAX_ROWS`, defaults to 20 as a placeholder because this section gave no number). Sign in with Google works in the code but was never tried with a real Google client. **Changed:** demo files are no longer deleted after 24 hours. The owner chose 720 hours (30 days) so open-mode files match the site's "kept for 30 days"; `DEMO_RETENTION_HOURS` now defaults to 720 (committed). **Update 30 Dec 2026:** the January alpha limits are 10 lifetime scans per account, 5 pages per scan, 10 scans per IP per UTC day and a demo export of the first 100 rows (commit `e550496`); the numbers in this note were the 25 Dec values and are revisited after January. The demo policy is the only request limit that exists; there is no general rate limiting (section 16).

## 6. Business model (open decision)

Options:

1. **Private service first.** Process documents for 2 to 3 CA firms by agreement, for a monthly or per-batch fee. Uses real documents to harden the product, earns money early, and does not need billing built.
2. **Prepaid page packs.** Customers buy pages (for example via Razorpay) and use them any time. Low commitment.
3. **Monthly subscription.** Tiers by pages per month. Best once customers send documents every month.

Proposed path (v0.4, decided): **self-serve first.**
1. **Subscription for a single CA or user** (Razorpay later; the free demo in section 5 leads into it).
2. **Contact form for firms.** A firm that wants to use it as a tenant contacts us; we onboard it as a tenant on the shared core. *(30 Dec 2026: the service options, firm-wide limits, packages and sign-in methods are written up in `docs/firm-service-architecture.md`; limits are per user today and a firm pool is not built.)*
3. **Scale on demand.** When demand shows, scale the VM. A private service, or an on-premises / new-software deployment that keeps documents on the client's premises, uses the same modules (sections 8.5 and 9).

Packs and tiers are decided after the first subscribers. The private-service pilot (step 6) is no longer the first step.

> **Status 25 Dec 2026 (v0.6):** self-serve first is what was built. The contact form for firms is **Implemented** as an email link on the landing page. Subscriptions, Razorpay and prices are **Pending**: the plans module (trial page cap, packs, annual plan) is built and an operator grants packs by hand; the pricing page says plainly that prices are not set. Price examples in this section are India-specific and are kept as history only; the product is now for a worldwide audience, and the plans screen takes its currency from the client's config (default INR).

### 6.1 What the business model means for the architecture

The model is expected to change three times (private service, packs, subscription) and to differ per client (a firm on a flat monthly fee, a demo user on a 2-scan cap). So everything that varies with the model must live outside the core:

| Varies with the business model | Stays in the core (never varies) |
|---|---|
| Free-demo limits, page quotas, plan tiers | Accept a file, store it, create a job |
| Prices, Razorpay, invoices | Run the job through the configured modules |
| Watermarking and row limits on export | Identity of the caller (who is this) |
| Which document types a client may use | Retention and deletion |
| | Module registry and health checks |
| | Audit log (no document content) |

The core only asks two questions of a business module and works without it: "may this caller do this?" (`authorize`) and "record that this happened" (`usage`). With no business module configured, the answers are "yes" and "ignore". The private-service pilot (step 6) therefore needs no billing code.

Price reference points from competitors seen in a December 2026 search (verify before relying on them): about ₹399 to ₹999 per month for bank statement converters, about ₹599 per month for an invoice tool, and about ₹7,000 per year for Vyapar TaxOne. Final prices come after customer interviews.

## 7. Constraints (same as the other VM projects)

- Oracle VM with 1 GB RAM and a 6 GB swap file, 200 GB storage.
- Run as the `ubuntu` user, not root. Project folder: `/home/ubuntu/ai-agents/<project-name>`.
- No local models beyond OCRia-nano, no headless Chrome, no Redis, no Docker.
- Scheduled work through cron with `flock`; one step built at a time, each approved before the next.
- `context.md` handoff file kept up to date.
- Free-tier services where possible.

> **Status 25 Dec 2026 (v0.6):** the backend now targets a small Linux VM of the owner's choosing ("the owner's own server"), not specifically Oracle, with the same sizing guide (1 GB RAM, swap, no Docker, no Redis, no headless browser). The installer uses `/opt/lipiparse` (code), `/etc/lipiparse/<id>/` (config) and `/var/lib/lipiparse/<id>/` (data), systemd `MemoryMax` limits and a retention timer with `flock`, not the `/home/ubuntu/ai-agents` path or a plain cron entry. The memory limits are estimates from a laptop run; the VM benchmark is **Pending** (questions 3, 7, 9, 17).

## 8. Tech stack (sized for 1 GB RAM)

| Layer | Choice | Why |
|---|---|---|
| Web server / TLS | Caddy (API only) | Small, automatic HTTPS; no longer serves the frontend |
| Frontend | Static Nuxt `generate` build on GitHub Pages | No Node server; costs nothing; deploys from git |
| API (core + modules) | Python FastAPI, one Uvicorn worker per module | Modules are separate processes behind one contract (section 8.2) |
| OCR | LiteParse with OCRia-nano-1.5 (CPU) | About 55 MB of weights, no GPU |
| Queue | SQLite table | Replaces Redis |
| Worker | One separate process, one job at a time | Keeps memory under control |
| Database | SQLite (WAL mode) | No database server |
| File storage | Local disk, auto-delete after set retention | 200 GB is ample |
| Excel export | openpyxl | Lightweight |
| Auth | Google OAuth | Simple, supports the demo limits |
| Payments | Razorpay (later) | India-first |
| Process control | systemd with `MemoryMax`, cron cleanup | Protects the VM |

> **Status 25 Dec 2026 (v0.6): what each row became.**
>
> | Layer | PRD choice | Built |
> |---|---|---|
> | Web server | Caddy (API only) | Same; Caddyfile written, never validated or run |
> | Frontend | Static Nuxt `generate` | **Changed:** Next.js 16 static export on GitHub Pages |
> | API | FastAPI, one Uvicorn per module | Same; `deploy/` also has a merged-modules option for the 1 GB limit |
> | OCR | LiteParse with OCRia-nano-1.5 | **Changed:** LiteParse with Tesseract; OCRia-nano opt-in |
> | Queue, worker | SQLite table, one process | Same; round-robin across tenants |
> | Database | SQLite (WAL) | **Changed:** SQLite encrypted with SQLCipher |
> | File storage | Local disk, auto-delete | **Changed:** local disk, gzip then AES-256-GCM, strict keys per tenant |
> | Excel export | openpyxl | Same (also csv, md) |
> | Auth | Google OAuth | Same: Google ID token, one allowed origin, no cookies |
> | Payments | Razorpay (later) | **Pending** |
> | Process control | systemd `MemoryMax`, cron cleanup | Same; retention is a systemd timer |
>
> New dependencies in the backend: `pypdf` (locked PDFs), `cryptography` (file encryption and Drive tokens), `sqlcipher3` (database), `google-auth`, `httpx`.

A Spring Boot API is not recommended on this VM: the JVM plus the Python OCR worker would compete for 1 GB. Spring Boot is a reasonable choice if the product later moves to a larger server. Section 8.2 makes that a per-module swap, not a rewrite.

## 8.1 Deployment shape

```
Browser ──► GitHub Pages (static frontend, public, no secrets)
   │  HTTPS + CORS, Bearer token
   ▼
Caddy (VM) ──► core (:8000) ──► ocr module        (:8101)
                  │        ├──► doc-bank module    (:8102)
                  │        ├──► doc-gst module     (:8103)
                  │        ├──► export module      (:8104)
                  │        └──► policy module      (:8105, optional: demo limits, quotas, billing)
                  └── SQLite + local file store (core only)
```

- Each box is one systemd unit with its own `MemoryMax`. Estimated cost of an idle FastAPI process is 40 to 70 MB (to be measured in step 0), so 5 modules plus the OCR worker must be benchmarked against the 1 GB limit; modules that are rarely used can be merged into one process without changing the contract.
- Modules listen on `127.0.0.1` only. Only the core is reachable through Caddy. Modules never talk to each other; the core orchestrates.
- Only the core owns the database and the file store. Modules receive bytes or JSON and return JSON, so replacing one cannot corrupt data.

## 8.2 Module contract (the part that makes py to Spring Boot a swap)

Every module, in any language, implements the same three things:

| Endpoint | Purpose |
|---|---|
| `GET /health` | `200` when ready |
| `GET /manifest` | `{name, kind, version, contract_version, capabilities[]}` |
| One kind-specific endpoint (below) | The actual work |

| Kind | Endpoint | Input | Output |
|---|---|---|---|
| `ocr` | `POST /extract` | file bytes, language hint | pages with text blocks and positions |
| `document` | `POST /parse` | OCR output, document type | structured rows, plus `POST /validate` returning checks (pass/fail, message, row) |
| `export` | `POST /render` | structured rows, format (`xlsx`, `csv`, later `tally`), options | file bytes |
| `policy` (optional) | `POST /authorize`, `POST /usage` | caller, action, pages | `{allow, reason, limits}` / `{ok}` |

Rules:
- The contract is an OpenAPI file in the repo (`contracts/*.yaml`), versioned. The core refuses a module whose `contract_version` it does not support.
- Language-neutral contract tests (one test suite per kind, run over HTTP against a URL) are the definition of "correct". A Spring Boot replacement is accepted when it passes the same suite; no other module changes.
- Errors use one shape: `{code, message, retryable}`. The core retries only `retryable` errors.
- No module logs document content (section 10).
- The OCR module sits behind `ocr` `POST /extract` for the licence reason in section 9: swapping OCRia for Tesseract is a module swap.

## 8.3 The core (independent of the business model)

The core is a small module that knows nothing about GST, bank statements, prices or Razorpay. It does:

1. **Identity:** verify a Google ID token (or a client-issued token) and produce a `caller` id. Which identity provider is a core config value, not a code change.
2. **Files and jobs:** `POST /jobs` stores the upload and queues a job (SQLite table); one worker runs one job at a time.
3. **Pipeline:** runs the client's configured steps in order, for example `ocr` then `document:bank` then `export`. The steps come from config, not code.
4. **Registry:** reads `modules.yaml`, checks `/manifest` and `/health`, and reports module status at `GET /status`.
5. **Policy hook:** before a job, call `policy.authorize` if configured; after, call `policy.usage`. Not configured means allow.
6. **Retention and audit:** delete files after the configured period; log events (who, when, module, result), never content.

The core must not import any business or document-specific code; a dependency check in CI (section 12.1, task 1) enforces this.

## 8.4 Frontend on GitHub Pages

- Build once with `nuxt generate`; publish with a GitHub Actions workflow to Pages. Use a custom domain so the API and frontend share a registrable domain.
- The frontend reads `config.json` at runtime (API base URL, enabled document types, branding, which screens to show). One build serves every client; a client's differences are data, not a rebuild. Serving `config.json` from the client's own API (`GET /public-config`) keeps client names and settings out of the public repository.
- Pages is public and static: no secrets, no keys, no client documents in the repository. Documents go browser to the VM only.
- Cross-origin rules: the API allows only the Pages origin (CORS allow-list per client), uses `Authorization: Bearer` tokens rather than cookies, and rejects other origins.
- The frontend talks only to the core. It never calls a module directly, so module swaps are invisible to it.
- Pages gives no server-side redirects or headers: set security headers on the API responses, and keep a `404.html` fallback for client routes.

> **Status 25 Dec 2026 (v0.6): Partly.** Built with **Next.js** (`next build` with `output: 'export'`), not Nuxt. `config.json` holds only `apiBase` and the contact address; branding, document types, limits, screens, the trial, plans and Drive availability come from the core's `GET /public-config`, so one build still serves every client. The Content-Security-Policy is a meta tag (Pages cannot send headers) and keeps `script-src 'unsafe-inline'` as a known limit; `npm run check:out` fails the build on secrets, a mismatch between `apiBase` and the CSP origin, an over-budget bundle (250 KB gzip) or a missing privacy page. `404.html` exists. The workflow hard-codes the base path to the repository name and does not pass `NEXT_PUBLIC_SITE_ORIGIN`; a custom domain needs a workflow edit (manual, later). The site stays on github.io for now; on a project path crawlers ignore `robots.txt`.

## 8.5 Per-client deployment and flexibility

A client is a folder of config, not a branch of code:

```
clients/<client-id>/
  modules.yaml     # which modules, their URLs, pipeline per document type
  core.env         # identity provider, retention days, CORS origin, limits
  public-config.json
```

- `modules.yaml` example: `document.bank: http://127.0.0.1:8102` for one client and `http://10.0.0.5:8080` (a Spring Boot build) for another, with no change to the core or frontend.
- A module can be enabled for some clients only (a client that does not buy investment statements simply has no `document:investment` entry).
- Business model per client: `policy` points at the demo-limits module for the public demo, at a flat-fee module for a private firm, or is absent.
- **Decision (v0.3): one shared multi-tenant core on the single 1 GB VM.** Users, subscribers and clients are tenants. Every `caller` carries a `client_id`; every job, file and audit row is tagged with it; each tenant has its own folder under the file store; every query is scoped by `client_id`. Tenant-isolation tests are mandatory (see Task 2 and 8 in section 12.1).
- **Growth path:** scale the VM first. A large client may later get its own deployment on their side, using the same config folder (`clients/<client-id>/`) and the same modules. Until then, no per-client instances.
- **Deploying at a client (later, not now):** this ships our modules and the OCR model to their site, which needs LlamaIndex's written permission (section 9) and a plan for protecting our code. Decide it when a client asks.

### 8.5.1 Private-client access key (decision: access to the service only)

- The key controls **access to the service**. It does not protect document confidentiality from us: the server must read documents to run OCR. Confidentiality comes from HTTPS, per-tenant access, short retention and no content in logs (section 10).
- We issue the key to a private client. It has an expiry date, a `client_id`, and can be revoked.
- The core asks the identity step to verify the key and produce `caller` (with `client_id`). When a key is expired or revoked, the core returns `401 key_expired`, creates no job, and does not delete existing files; retention rules still apply to stored files.
- **Status 25 Dec 2026 (v0.6): still Pending.** There is no `identity` module kind and no key; the core has Google sign-in, an allow-list (Workspace domains and addresses) and an open mode for any Google account. The text below stays as the design.
- **Not built now.** It will be implemented later as a replaceable module on the existing contract (an `identity` kind alongside `policy`), reusing the same core hooks. Until then, the core uses Google sign-in for demo users and a fixed allow-list for the pilot firms.

## 8.6 What to keep out of the core and modules, for now

- No plugin loading inside a process, no message broker, no service mesh, no Docker (still excluded by section 7). Plain HTTP between local processes is enough.
- No second module implementation is written speculatively. The contract and its test suite exist so one can be added later.

## 8.7 Risks added by this design

- More processes on 1 GB: measure in step 0; merge low-use modules into one process if needed.
- Contract drift between implementations: the shared contract tests are mandatory in CI for every module.
- Latency added by local HTTP hops is small next to OCR time, but confirm in step 0.
- Public repository for the frontend: review every commit for client names or secrets.
- Shared core means one tenant-scoping bug can expose another tenant's documents: every storage and query path takes `client_id`, with automated cross-tenant tests.
- One heavy tenant can starve the others on 1 GB: the single-job worker needs a fair queue (round-robin by `client_id`).

## 9. Licence

OCRia-nano is under a model licence that requires a commercial licence for any OCR or extraction product that competes with LlamaParse or LlamaCloud, whatever the size. Written confirmation from LlamaIndex is needed before charging customers. Keep the OCR engine behind an `extract(file)` interface so it can be swapped for another engine (for example Tesseract) if permission is refused.

> **Status 25 Dec 2026 (v0.6): Partly.** The interface exists (`POST /extract` on the `ocr` contract, and an `Engine` protocol inside the module). The default engine is the Tesseract that LiteParse bundles, which is the fallback named here; OCRia-nano is not pulled and its model licence has not been accepted. LlamaIndex's written answer (question 4) is still outstanding, so the licence risk is open if OCRia-nano is switched on. Public copy never names the OCR engine.

## 10. Privacy and security

Financial documents are sensitive. v1 needs: HTTPS only, per-user access to files, short retention with automatic deletion, no document content in logs, a clear privacy page, and encrypted backups of the database only (not of documents).

> **Status 25 Dec 2026 (v0.6).** HTTPS (Caddy, automatic certificates), per-user and per-tenant access, automatic deletion, no content in logs (an audit table records who, when, event and reason, never content) and a privacy page are **Implemented** in the code and the site; the deployment pieces had never run on a real server *(update 30 Dec 2026: they were run once on an Oracle VM, see section 16)*. **Encryption was added** after this section was written: every stored file is compressed then encrypted with AES-256-GCM through the storage adapter, and the whole `core.db` (extracted rows, file names, party names, settings, the search index, every revision) is SQLCipher-encrypted, both from one `FILE_KEY`. Only the first listed key encrypts; any listed key decrypts, which allows rotation. The core, worker and retention job refuse to start without a valid key and refuse an unencrypted `core.db`; there is no migration because the backend is not deployed (on a development machine, delete the data folder once). **A lost key means lost accounts, history, data and files.** The key lives in the server's `core.env` and must be kept apart from backups. Google Drive refresh tokens keep their own key (`DRIVE_TOKEN_KEY`). Public copy says stored files are encrypted and says nothing about the algorithm or the OCR engine (a test pins the wording). It makes no statement about anything that is not encrypted, and this PRD should not be quoted in public copy for that. The "encrypted backups of the database only" rule is **Pending** as a procedure: there is no backup script, schedule or tested restore, and the key must be stored apart from the backups. `docs/project-brief-and-storage-options.md` is internal and records the design choice (SQLCipher inside SQLite rather than encrypted files beside the database); its note "awaiting approval; not built yet" is out of date, the database encryption is built.

### 10.1 Stored files, history and Google Drive (v0.5 decisions)

> **Status 25 Dec 2026 (v0.6).** Retention (30 days, nightly job), lossless gzip, the history screen with preview, download and delete, the keep-history switch with a 7-day grace (switching back on within 7 days cancels the deletion; an audit row without content is written), and Google Drive option A (server upload with an encrypted refresh token, `drive.file` scope, background upload at export, up to 3 attempts, a failed upload never fails an export, disconnect deletes the token and can delete server copies) are **Implemented**. Drive is **Partly**: real Google OAuth and Drive calls were never run, Drive is off by default, and Drive sub-folders per party are not built. The storage adapter exists with `put`, `get`, `delete` and `list`, but only the `local` implementation; the `s3` one is **Pending** (question 35 is still open). Caddy compression is in the Caddyfile, unvalidated. The "not encrypted at rest" statements below are **Superseded**: stored files are encrypted (section 10 status note). For open-mode tenants the 24-hour demo rule became 720 hours. The capacity figures were never measured (questions 17 and 27).

**Retention on the VM**
- Uploaded files, converted files and result data are stored on the VM **compressed**, for up to **30 days**, then deleted by the nightly job. This replaces the earlier open question 19 (how long to keep paid users' files) for paid users; the free demo still deletes at 24 hours (section 5).
- Compression helps text, JSON and CSV a lot, but PDFs, JPGs and `.xlsx` are already compressed and shrink little. Compress what benefits (for example `zstd` or `gzip` for results and text) and measure before promising storage numbers.
- **Decision (v0.5 addendum 2): compression is lossless only.** Stored files are compressed with `gzip` (or `zstd`) and restored byte for byte, so content and format are never changed. No lossy recompression of PDFs or images. Files that are already compressed (PDF, JPG, `.xlsx`) are stored as they are when compression saves little.
- **Compressed requests and responses:** Caddy serves API responses with `encode zstd gzip` (JSON, CSV, Markdown and text compress well). The browser decompresses transparently, so content and format are unchanged. Already compressed downloads are not compressed again.
- Capacity check, using an assumed 1 MB per page average (to be replaced by measured values): 200 GB over 30 days allows about 6.6 GB a day, which is roughly 6,600 pages a day. The OCR throughput on 1 GB (question 17) is likely to be the tighter limit.
- The privacy page must say files stay 30 days and ~~are **not encrypted at rest** (decided, question 26)~~ **(Superseded: see `docs/superpowers/specs/2026-12-22-file-encryption-design.md` and `docs/superpowers/specs/2026-12-25-encrypted-database-design.md`. The privacy page now says every stored file is encrypted.)** This does not apply to Google Drive tokens: they are credentials and are stored encrypted (see the Drive decision below).

**History screen.** The user sees past jobs (name, date, party, status), can **preview** and **download** the original and the converted files, search them (section 4.1), and delete any one at once.

**User setting: keep history** (default on)
- If the user turns it **off**, that user's stored files, results and search index are kept for a **7-day grace period** and then deleted by the nightly job run (decided in addendum 2; the first draft deleted at the next nightly run). My reading of "keep all user data for 7 days": the grace period applies from the moment the user switches history off. New jobs after that are deleted by the same 7-day rule. The user is told this before confirming, and can switch history back on within the 7 days to cancel the deletion.
- Deletion removes files, result revisions and FTS rows for that user, and writes an audit row (who, when, how many items), never content.
- After the 7 days, deleted files are not recoverable; a user who turns history on again then starts with an empty history.

**Google Drive (optional, replaces server storage when the user wants it)**
- The user clicks "Connect Google Drive". The app creates a default folder named after the product (`LipiParse/`, with optional sub-folders per party) and saves **both the uploaded file and the converted files** there.
- Scope: the narrowest one, `drive.file` (only files the app creates), to keep Google's review light and the permission small. Verify the current Google rules before launch (question 20).
- When Drive is connected, the user can switch server history off; the server copy is then deleted after the same 7-day grace period (see above). The history screen reads from Drive.
- **Decision (addendum 2, question 23): at export time a background job uploads to Google Drive, if the user has enabled it.** My reading: "background" means the server does the upload (option A below), so it works even if the user closes the tab. If you meant the browser uploading in the background while the tab stays open, say so and we use option B. The two options were:
  - **A. Server uploads** with a stored refresh token: works when the tab is closed, but we hold a long-lived token to the user's Drive, which must be stored encrypted and revoked on disconnect.
  - **B. Browser uploads** with a short-lived token from Google sign-in: we never hold a long-lived token, but the upload happens only while the tab is open.
  - **Chosen: A (confirmed, question 33).** Consequences: we store a long-lived Drive refresh token per user. It is stored **encrypted** (a credential, not a document, so the "no encryption at rest" decision does not cover it), is deleted when the user disconnects, and is never logged. The scope stays `drive.file`. An export always succeeds locally first; the Drive upload runs after it, retries a few times, and shows its status in the history screen.
- Disconnect: stop saving, keep what is already in Drive (it is theirs), and offer to delete server copies.
- Expired or revoked Drive token: the job still completes and results stay available for the retention period; the user is told the Drive save failed and can retry.

**File storage backend (decision, addendum 2).** Files sit on the VM's local disk at first, compressed with gzip. To allow a later move to Oracle Cloud object storage or another cloud store without changing the rest of the system, all file access goes through one **storage adapter** inside the core: `put(key, bytes)`, `get(key)`, `delete(key)`, `list(prefix)`. Two implementations are planned: `local` (now) and `s3` (any S3-compatible store; Oracle Object Storage offers an S3-compatible API, to be confirmed). The backend is a core config value, so migration is: copy the objects, switch the setting. Open points: the free allowance and price of the chosen cloud store, added latency for preview and download, and what the privacy page says about where files live (question 35).

## 11. Success criteria

Validation phase (before building much):
- 10 conversations with accountants.
- 3 or more describing the same painful problem and agreeing to a paid trial or sharing redacted sample documents.

Product phase:
- At least 95% of bank statement rows pass the balance check on test documents (target to be revised after seeing real documents).
- Median processing time per page on the VM, measured in step 0 below.
- First paying customer.

> **Status 25 Dec 2026 (v0.6): none of these is met or measurable yet.** No accountant interviews, paid trials or customers are recorded in the repository. The 95% balance-check target cannot be measured because the server has no balance check (section 0.2). Median seconds per page has only a laptop figure (about 0.6 s per page across 20 sample pages, 166 MB peak, Tesseract); the VM step is pending. On 12 local sample bank statements (third-party samples kept outside the repository), two layouts still read wrong and some have a few extra rows. *(Update 30 Dec 2026: on 121 public example statements, 73 read cleanly, 28 have extra rows and 15 read wrong by the share of rows carrying an amount, a heuristic and not a hand check; the two layouts, Barclays and Bank of America, improved and are not perfect.)* No usage numbers exist, and none may be invented.

## 12. Build plan (one step at a time, each approved)

0. **Benchmark:** install LiteParse and OCRia-nano on the VM; process 20 real or sample pages; record time and peak memory. Also test Gujarati and Hindi samples.
1. Pick the first document type (from interviews) and write its extraction and validation rules.
2. Upload, job queue, worker and result screen.
3. Google login and the free demo limits.
4. Excel export and watermark logic.
5. Retention cleanup, systemd limits, privacy page.
6. Private-service pilot with 2 to 3 firms; collect failures.
7. Payments and plans.
8. Second and third document types.

> **Status 25 Dec 2026 (v0.6).** 0 Benchmark: **Partly** (laptop only; VM pending). 1 First document type: **Partly** (the generic table was chosen, not a bank-specific module). 2 Upload, queue, worker, result screen: **Implemented**. 3 Google login and demo limits: **Implemented** in code, not tried against real Google. 4 Excel export and watermark: **Implemented**. 5 Retention, systemd limits, privacy page: **Implemented** in the repository, run on a VM once on 29 and 30 Dec 2026 (alpha). 6 Private-service pilot: no pilot is recorded in the repository. 7 Payments and plans: **Partly** (plans module only). 8 Second and third document types: **Pending**. Work added outside this list: encryption (section 10), the public site, the document-details feature (section 15), the deployment guide.

## 12.1 Module build plan (tasks for steps 2 to 5)

> **Status 25 Dec 2026 (v0.6):** the per-task status is in section 0.4. The task text below is the original plan; where it names Nuxt, AG Grid or `docx` previews, section 0.3 says what was built.

Each task ends with a runnable check and one commit. Names below are the decisions later tasks rely on.

**Global constraints:** Python 3.x with FastAPI on the VM; modules bind `127.0.0.1`; no document content in logs; contract version string `ca-extract/1`; project folder `/home/ubuntu/ai-agents/<project-name>`.

### Task 1: Contracts and contract tests
- Files: `contracts/ocr.yaml`, `contracts/document.yaml`, `contracts/export.yaml`, `contracts/policy.yaml`, `contracts/tests/` (HTTP tests taking a `--base-url`).
- Produces: the endpoints in section 8.2; `pytest contracts/tests --base-url <url> --kind ocr|document|export|policy`.
- Check: tests run against a stub server and fail against a server missing `/manifest`.
- Also add a CI check that `core/` imports nothing from `modules/` (see section 8.3).

### Task 2: Core skeleton
- Files: `core/app.py`, `core/registry.py`, `core/jobs.py`, `core/store.py`, `core/policy_client.py`.
- Produces: `load_registry(path) -> Registry`, `Registry.check() -> dict[str, ModuleStatus]`, `GET /status`, `POST /jobs`, `GET /jobs/{id}`; policy client returning allow when unconfigured.
- Check: core starts with an empty policy entry and accepts a job; with a policy stub that denies, the job is rejected with the stub's reason.
- Tenancy: every job and file row carries `client_id`; `GET /jobs/{id}` for another tenant's job returns `404`; a test creates jobs for two tenants and proves neither can read, list or delete the other's; the queue serves tenants round-robin.

### Task 3: Pipeline runner and worker
- Files: `core/pipeline.py`, `core/worker.py`.
- Produces: `run_pipeline(job, steps) -> JobResult`, steps read from `modules.yaml`; one job at a time; retry only `retryable` errors.
- Check: a three-step pipeline over stub modules produces a result; a non-retryable error fails the job once.

### Task 4: First OCR module
- Files: `modules/ocr_liteparse/app.py`.
- Produces: `POST /extract` per the contract.
- Check: passes `contracts/tests --kind ocr`; peak memory and seconds per page recorded in `context.md` (this is step 0's benchmark).

### Task 5: First document module (type chosen in step 1)
- Files: `modules/doc_<type>/app.py`, `modules/doc_<type>/rules.py`.
- Produces: `POST /parse`, `POST /validate` with the section 4 checks (for a bank statement: running balance equals previous balance plus credits minus debits).
- Check: passes `contracts/tests --kind document`; a row with a broken balance is returned as a failed check.

### Task 6: Export module
- Files: `modules/export_xlsx/app.py`.
- Produces: `POST /render` for `xlsx` and `csv`, with `options.watermark` and `options.max_rows`.
- Check: a file rendered with `max_rows=5` has five data rows.

### Task 7: Frontend on GitHub Pages
- Files: `frontend/` (Nuxt), `.github/workflows/pages.yml`.
- Produces: upload, job status, result with validation checks, download; runtime `config.json`.
- Check: the Pages build loads against a local core with a CORS allow-list set to the Pages origin, and a request from another origin is rejected.

### Task 8: Identity, demo limits and retention
- Files: `core/identity.py`, `modules/policy_demo/app.py`, `core/retention.py`, cron entry with `flock`.
- Produces: Google ID token verification into `caller`; `policy_demo` enforcing 2 lifetime scans, 3 pages, 3 per IP per day; deletion after 24 hours for demo files.
- Check: the third demo scan is refused; files older than the retention are removed; with `policy` removed from `modules.yaml` the same scan is allowed.

### Task 9: Per-client bundle
- Files: `clients/<client-id>/*`, `deploy/install_client.sh`.
- Produces: one command that installs the client's `modules.yaml`, env and systemd units.
- Check: two clients on the same VM use different module URLs for `document.bank` without code changes.

### Task 10: History, retention and user settings
- Files: `core/storage.py` (adapter), `core/history.py`, `core/retention.py` (extend), `core/settings.py`, `core/search.py`, cron entry with `flock`.
- Storage adapter: `Storage.put(key: str, data: bytes) -> None`, `get(key) -> bytes`, `delete(key) -> None`, `list(prefix) -> list[str]`; `LocalStorage` now, `S3Storage` later; stored objects are gzip-compressed and decompress to identical bytes.
- Produces: `GET /jobs` (scoped by `client_id` and user), `GET /jobs/{id}/file`, `PUT /me/settings {keep_history: bool}`, `GET /search?q=`; files and results stored compressed; nightly `run_retention(now) -> RetentionReport`.
- Check: a job older than 30 days is removed; with `keep_history=false` nothing is removed for 7 days, then all that user's files, results and search rows are removed and an audit row is written without content; switching history back on within the 7 days cancels the deletion; a stored file read back is byte-identical to the upload; another tenant's data is untouched.

### Task 11: Preview, edit and search screen
- Files: `frontend/` (viewer components, editable grid, split view), `core/results.py` (revisions).
- Produces: `GET /jobs/{id}/result`, `PATCH /jobs/{id}/result` with `base_revision`; export reads the latest revision.
- Check: editing a cell creates revision 2 and leaves revision 1 intact; a stale `base_revision` is rejected; PDF, image, `.docx`, CSV and Markdown preview in the browser; an unsupported type shows "download only".

### Task 12: Google Drive save (server-side background upload at export)
- Files: `core/drive.py`, `core/drive_worker.py`, `frontend/` (connect and disconnect screens, upload status in history).
- Produces: `POST /me/drive/connect`, `DELETE /me/drive`; an export queues `upload_to_drive(job_id)` which runs in the background if the user enabled Drive; default folder `LipiParse/` with optional sub-folder per party; original and converted files saved; refresh token stored encrypted.
- Retry: up to 3 attempts; a failed upload never fails the export.
- Check: with `drive.file` scope the app can create and read its own folder only; disconnecting deletes the stored token, stops saving and offers server-copy deletion; an expired token shows a retry message without failing the export.

### Task 13: Parties and password-protected PDFs
- Files: `core/parties.py`, `core/pdf_unlock.py`, `frontend/` (party picker, password prompt).
- Produces: `party` on every job (name, created by user, scoped by `client_id`); `unlock_pdf(data: bytes, password: str) -> bytes` using `qpdf` or `pikepdf`; the password is used in memory only and is never stored or logged.
- Check: a locked PDF fails with `password_required`, succeeds with the right password and fails with `password_wrong` otherwise; the password does not appear in the database or logs; history can be filtered by party; Drive sub-folders follow the party name.

### Task 14: Saved templates (v1.1)
- Files: `core/templates.py`, `frontend/` (save and apply template).
- Produces: a template is a saved column mapping and header fix for a party or layout (`name`, `party_id`, `mapping`), applied to the next job's result before the user reviews it. No AI.
- Check: a template saved from one edited result is applied to a second file of the same layout and produces the same column mapping; a template from another party is not visible.

### Task 15: Audit Ledger compare (v1.2)
- Files: `modules/compare_ledger/app.py`, `contracts/compare.yaml`.
- Produces: new module kind `compare` with `POST /compare` taking two parsed ledgers and returning four lists: matched, only in ledger 1, only in ledger 2, amount differs; matching by date and amount; a period mismatch warning.
- Check: passes `contracts/tests --kind compare`; two fixtures produce the expected four lists; ledgers for different periods return the warning. Free for all plans (policy module marks it free).

### Task 16: Page-capped trial, page packs and annual plan
- Files: `modules/policy_plans/app.py`, `frontend/` (plan screen).
- Produces: `policy.authorize` enforcing a trial with a **page cap** and a time cap, page packs that add credit, and an annual plan; prices are configuration, not code (section 6.1). Razorpay checkout is a separate step after the first subscribers.
- Check: a trial user is refused at the page cap with a clear message; buying a pack (stub payment) raises the cap; the annual plan removes the cap.

Content work (no code, tracked separately): SEO pages per use case and per bank layout, and how-to videos.

Review focus (cases the PRD does not state but a user will hit): a module that is down mid-job (job fails with a clear message, no data loss); a corrupt or password-protected PDF; a file larger than the page limit; two uploads at once (queued, not dropped); a module returning an unsupported `contract_version`; an expired Google token during a long job.

## 13. Risks

- Licence permission refused.
- Slow OCR on the shared VM CPU (unmeasured; step 0 decides if the VM is enough).
- Crowded market with free tools.
- Accuracy on bad scans; trust is lost if the validation step lets errors through.
- Customers unwilling to upload client documents to a small new service.
- **Licence vs the v0.4 scope:** self-serve PDF to Markdown (and plain PDF/Doc to Excel) is a "file in, text out" service, the case section 9 says needs a commercial licence. Charging before written permission is a legal risk. Mitigation: get LlamaIndex's written answer first, or run these conversions on Tesseract behind the `ocr` contract.
- **No clear differentiator in the first release:** free converters already do plain PDF to Excel and PDF to Markdown (section 2). Without validation, review or better accuracy on poor scans and Gujarati/Hindi documents, there is little reason to pay a subscription.
- **Self-serve abuse and cost on 1 GB:** a public self-serve service invites many uploads, multi-account demo abuse and a single-job worker that queues up. Needs per-account and per-IP limits, a fair queue, and a measured pages-per-hour ceiling.
- **Subscription before billing is built:** the first paid users need Razorpay and plan enforcement, which the old plan deferred to step 7.
- **Established competitor in the same region:** LedgerConnect (section 2.1) already offers bank, invoice and ecommerce conversion with review, Tally posting and certifications, at a low annual price. Competing head-on without a clear reason to switch is the main business risk.
- **Redacted sample PDFs are not a full test set:** accountants' documents may be unrepresentative or contain client data; they need a redaction and handling rule.

> **Status 25 Dec 2026 (v0.6): risks that became real or new.** Licence and differentiator risks are unchanged. Open sign-in for any Google account (a decision since v0.5) makes the abuse and cost risk concrete: the only request limit is the free-demo policy, and rate limiting is not built (section 16). Public claims must not run ahead of the code: there is no balance, GSTIN or totals check. A lost `FILE_KEY` destroys all data. The first real deployment is untested, so the installer, units and Caddyfile may fail on first use. The sample documents are third-party and stay out of the repository.

## 14. Open questions

1. ~~Which document type first?~~ Decided: PDF to Excel, Doc to Excel, PDF to Markdown (section 4).
2. ~~Private service or self-serve first?~~ Decided: self-serve, subscription for single CAs/users first; contact form for firms as tenants. Price still open.
3. What does the VM actually deliver on step 0? Deployment to the VM is not at the start: build and test locally first, then deploy (my reading of "will deploy at VM not at start"; the benchmark still has to run on the VM before launch).
4. Does LlamaIndex accept this use? Still open, and now more important: self-serve plus PDF to Markdown is the case the licence targets.
5. ~~Do accountants agree to share sample documents?~~ Yes, accountants agree to share PDFs. Next: collect and redact them, and set the test set.
11. "Doc to Excel": Word `.docx`, scanned documents/photos, or both?
12. Price per subscription (single CA) and the free-demo limits for self-serve?
13. What makes this worth paying for over free PDF-to-Excel tools: validation, poor-scan accuracy, Gujarati/Hindi, a review screen, or something else? (Decides which `document` modules come first.)
14. If LlamaIndex refuses, is Tesseract accurate enough for the three conversions, and how will we measure it on the shared PDFs?
15. Does the first subscription need Razorpay and plan enforcement at launch, or can early users be invoiced manually?
16. What redaction and handling rule applies to the PDFs accountants share (who sees them, where stored, when deleted)?
17. What is the pages-per-hour ceiling of the 1 GB VM, and what happens at the limit (queue, reject, or scale the VM)?
18. When a firm uses the contact form, what do we offer: a tenant on the shared core, a private service, or on-premises software? Who decides and on what size or need?
6. ~~One shared core or one per client?~~ Decided: one shared multi-tenant core (section 8.5).
7. How many module processes fit in 1 GB alongside the OCR worker (step 0 measurement)?
8. ~~Which identity for private clients?~~ Decided: an expiring, revocable key from us that grants access to the service only (section 8.5.1); implemented later as an `identity` module.
9. How many tenants can share the 1 GB VM before it must be scaled (measure in the pilot)?
10. When a client wants an on-premises deployment, does LlamaIndex allow it (section 9)?
19. **Paid-user data retention (decided in the v0.5 addendum: 30 days compressed on the VM, user can switch history off; see section 10.1). The original wording follows for reference:** do paid users' uploaded files and results stay on our server (so they can come back to them later), or are they deleted after a set number of days (how many: 1, 7, 30)? Does the user choose? What do we say on the privacy page, and what does 200 GB of storage allow at the expected volume?
20. **Google Drive connection:** should paid users be able to connect Google Drive so results (or originals) are saved into a folder in their own Drive, so we keep less data on our server? Open points: which Google permission to ask for (the narrowest one, limited to files the app creates), what Google's app-verification process requires, whether it replaces or sits alongside server retention, and what happens when the user disconnects or the token expires.
21. **LedgerConnect (ledgerconnect.in):** an established Indian competitor (see section 2.1). What is our reason for a CA to choose us over them, and is that reason testable with accountants before building?
22. **Preview libraries:** which of the candidates in section 4.1 pass a licence check (commercial use allowed, no per-seat fee) and a size check for a static GitHub Pages build?
23. **Google Drive writes:** browser upload (no stored token) or server upload with a stored refresh token (section 10.1)? Is background saving with the tab closed a real user need?
24. **History off:** if a user turns history off and later wants an old file, is "deleted, not recoverable" acceptable, or do we keep a short grace period (for example 7 days)? The current rule deletes at the next nightly run.
25. **Edit trust:** does an edited result need an audit trail (who changed which cell and when) for CA firms, or is "revision 2, edited by you" enough?
26. **Encryption at rest:** should stored files on the VM be encrypted, given they stay 30 days? It adds key management and CPU cost on 1 GB.
27. **Compression benefit:** how much space does compression save on real PDFs, images and `.xlsx` (measure on the shared samples) before we promise capacity?
28. **Product name:** pick one from section 1.1, then check the domain, the trademark register, and how it reads as a Drive folder name.
29. **Which borrowed features first:** confirm the v1 set in section 2.2 (review grid, parties, history, password PDFs) and the later set (templates, audit ledger compare, page packs) with accountants.

**Decisions on questions 22 to 29 (addendum 2):**
- **22 Viewers:** research in section 4.1.1. Open File Viewer (MIT) for preview; AG Grid Community or Tabulator for editing extracted data; File Viewer (`doc.file-viewer.app`) only after its licence is confirmed. Open File Viewer and File Viewer are preview-only.
- **23 Drive:** background upload at export, if the user enabled it (read as server-side, option A).
- **24 History off:** 7-day grace period, then deletion by the nightly job. Stored files are compressed losslessly; API responses use `zstd`/`gzip` compression; content and format never change.
- **25 Edit trust:** "revision 2, edited by you" is enough; no cell-level audit trail.
- **26 Encryption at rest:** none for documents. Drive refresh tokens are still stored encrypted. **Superseded** by `docs/superpowers/specs/2026-12-22-file-encryption-design.md`: stored files are now encrypted.
- **27 Compression and storage:** gzip for stored files, measured on the shared samples; a storage adapter lets files move to Oracle or another S3-compatible cloud store later.
- **28 Name:** LipiParse (domain and trademark still to check).
- **29 Borrowed features:** every "Adopt" row in section 2.2 is in this version (tasks 13 to 16).

**New open questions**
30. **File Viewer licence:** what licence covers `@file-viewer/web-full` (doc.file-viewer.app)? Its pages did not state one and the npm page was blocked.
31. **Univer free part:** are xlsx import and export included in the Apache-2.0 packages, or only in the commercial SDK? If commercial, FortuneSheet (MIT) is the fallback.
32. **DOCX editing:** is editing `.docx` files themselves (SuperDoc is AGPL, or paid) needed in this version, or is preview plus editing the extracted data enough?
33. **Drive upload reading:** ~~confirm "background upload at export" means the server uploads even when the browser is closed (option A); if you meant the browser, we switch to option B.~~ **Confirmed: option A (server upload with a stored, encrypted refresh token).** The export call must send the latest edited file (xlsx, or the Univer snapshot) to the server, so the Drive copy matches what the user exported.
34. **Grace period reading:** confirm "keep all user data for 7 days" means a 7-day grace after history is switched off, and that the 30-day retention for users with history on is unchanged.
35. **Cloud storage:** which store will hold files later (Oracle Object Storage or another S3-compatible store), what is its free allowance, and what does the privacy page say about where files live?

### Status of the open questions (v0.6, 25 December 2026)

| Question | Status | Where it stands |
|---|---|---|
| 3 VM delivery (step 0) | Open | Laptop numbers only |
| 4 LlamaIndex permission | Open | Tesseract is the default engine; OCRia-nano not enabled |
| 7, 9, 17 Processes, tenants and pages per hour on 1 GB | Open | Not measured on a VM; `MemoryMax` values are estimates |
| 10 On-premises and LlamaIndex | Open | Not asked |
| 11 "Doc to Excel" meaning | Answered by what exists | Scans and photos accepted; Word `.docx` input removed on 25 Dec and back since 30 Dec 2026 (text and tables, no OCR) |
| 12 Price and free-demo limits | Partly | Demo limits set (January alpha: 10 scans, 5 pages, 10 per IP per day, 100 export rows; were 2, 3, 3, 20); no price |
| 13 Differentiator | Partly | What is built is the original beside the data, editable cells, revisions, Gujarati and Hindi, and the review-before-export flow; not validation |
| 14 Tesseract accuracy | Open | Measured informally on 12 local statements (two layouts wrong, now improved) and by run on 121 public examples: 73 clean, 28 extra rows, 15 wrong (heuristic); real scans, Hindi and Gujarati untested |
| 15 Razorpay at launch | Open | Not built; an operator grants packs |
| 16 Redaction rule for shared PDFs | Open | Samples stay outside the repository |
| 18 Firms offer | Open | Contact form opens an email. Options for serving a firm (tenant on our server, VM per firm, firm's own machine), firm-wide limits (not built), packages and sign-in methods: `docs/firm-service-architecture.md`; nothing decided, no firm contacted |
| 19, 20, 24, 25, 27, 28, 29, 33, 34 | Answered in v0.5 and built | 27 (compression savings) was never measured on samples |
| 26 Encryption at rest | Answered, then reversed | v0.5 said none; files and the database are now encrypted |
| 21 Reason to choose us over LedgerConnect | Open | A comparison with gstextract.com was discussed and is not built |
| 22 Viewers | Answered, then changed | Native viewers were built (section 4.1 status note) |
| 23 Drive writes | Answered and built | Server upload; real Google never exercised |
| 30 to 32 Viewer and editor licences | Dropped | The libraries were not adopted |
| 35 Cloud storage | Open | Local disk only; the S3 adapter is pending |
| 36 (new) Public-launch abuse protection | Open | See section 16 |
| 37 (new) Custom domain | Open | Planned later, manual (section 15) |
| 38 (new) Analytics & SEO tooling (30 Dec 2026) | Decided, not yet wired | Cookie-free analytics: OpenAnalytics (`every-app/open-analytics`, `everyapp.com/docs/apps/analytics`, Cloudflare Workers/D1 via EveryApp; no cookies, no stored IPs/raw UAs, ~3 KB tag, funnels/goals/AI-assistant referrers) and/or Cloudflare Web Analytics. SEO & AI-visibility operator tool: OpenSEO (`every-app/open-seo`, bring-your-own DataForSEO API key; internal only, not loaded by visitors, do not run Docker on the 1 GB VM). Update `frontend/content/privacy.md` and `frontend/lib/csp.ts` in the same change that installs the tag. Note: OpenAnalytics *filters* bots; tracking crawler hits (`Googlebot`, `OAI-SearchBot`, `GPTBot`, `ClaudeBot`, `PerplexityBot`) still uses Cloudflare edge logs or Caddy access logs. |

## 15. New since v0.5 (not in earlier versions of this PRD)

Everything here is in the repository; "In progress" and "Pending" are marked.

**15.1 Audience, languages and positioning (decisions).** The product is for everyone worldwide, with no India-specific wording on public pages. Documents in Gujarati, Hindi and English are read, and Gujarati and Hindi text stays in its own script in the grid and in the Excel file; the landing page tells visitors another language can be added and points them to the contact form. The footer reads "Made with love by Indian Raj". The signed-in app still formats amounts and dates in the Indian way and defaults plan prices to INR. Positioning: "seen, not trusted blind" (the original beside the data); the public site claims no balance, GSTIN or totals check. Nothing public may state customer numbers, ratings or certifications.

**15.2 Open sign-in and per-user scoping.** Any Google account can sign in when `ALLOWED_EMAIL_DOMAINS=*`. In that mode the tenant must be listed in `DEMO_CLIENT_IDS`; the installer refuses a bundle that opens sign-in without it. Then each user sees only their own jobs, parties and templates (another user's is a `404` on every route), search, settings and Drive are per user, and files live for `DEMO_RETENTION_HOURS` (720). A firm tenant limited to a Workspace domain (the token's `hd` claim must match) or to listed addresses shares jobs and parties between colleagues. The client IP used by the free-demo limit is read from `X-Forwarded-For` only when the peer is a trusted proxy (`TRUSTED_PROXIES=127.0.0.1` behind Caddy).

**15.3 Encryption (Implemented).** One `FILE_KEY` (32 random bytes, base64) protects every stored file (gzip, then AES-256-GCM with the storage key as associated data, so a file moved to another job or tenant does not open) and the database (SQLCipher, key derived from the first listed key with HMAC-SHA256). Several keys can be listed for rotation. `python -m core.encrypt_files` converts files written before encryption and never deletes a source that differs; the installer runs it and re-keys `core.db` on install. The core refuses to start without the key, with an unencrypted database or with a key that does not open it, naming the variable but never the value. Tests read the encrypted database through the key. No migration of an older database is built: the backend is not deployed. Design: `docs/superpowers/specs/2026-12-22-file-encryption-design.md`, `docs/superpowers/specs/2026-12-25-encrypted-database-design.md` (still labelled draft, but built).

**15.4 Document details and images (Implemented; all 10 tasks done by the plan's own status, edit added 30 Dec 2026).** Plan: `docs/superpowers/plans/2026-12-25-document-details.md`; design: `docs/superpowers/specs/2026-12-25-document-details-design.md`. Goal: the Excel file reads like the PDF, with images and details first, then the transactions, then any text that follows them, so users do not retype customer data. Capture everything outside the table (chosen over fixed fields per bank or an AI model that fills fields): each detail is a `label`, a `value` and a `place` (before or after the table); a line printed on several pages is kept once; a label and value printed a few points apart are paired; a block that is only a colon is a separator. Constraints: details and images are stored in the encrypted database, written to Excel as text through the same formula guard, in CSV and Markdown they are left out on purpose, trial row limits apply to table rows only, details are editable (saved with the rows as one revision) but not searchable, at most 20 pictures and 5 MB, a picture that covers most of a page (the scan itself) is left out.

| Task | Status |
|---|---|
| 1 Local baseline of the 12 samples (no commit) | Done |
| 2 Contract additions (`details`, `images`, optional fields in the document, export and ocr contracts) | Done |
| 3 `doc_table` returns details, including the fix so footer text under the last transaction is read as a detail and not a table row | Done |
| 4 The store keeps details and images | Done |
| 5 The pipeline carries them and edits keep them | Done |
| 6 Excel layout with details and images | Done |
| 7 Download and Drive exports send details and images | Done |
| 8 `ocr_liteparse` returns the document's pictures | Done |
| 9 The result screen shows the details (the plan's status: "after" details below the grid) | Done |
| 10 Local regression on the 12 samples (the transaction rows must not change) | Done: all 12 passed; Excel opened the file with no errors shown, but a silent repair could not be ruled out |

The 25 Dec text of this section said the details were read-only on the result screen. Since commit `6382103` (30 Dec 2026) they are editable: each line is a label and a value with Remove, each group has Add detail, and the change is saved with the rows as one new revision; the export uses the latest revision. Details are still not searched, and CSV and Markdown still leave them out.

**15.5 Public site (Implemented, with the gaps in section 16).** Landing page with a four-step walkthrough using screenshots of the app, a "page to rows" figure and sample text in three scripts; content pages for bank statements, invoices (planned), audit ledger (planned), PDF to Excel, a bank-statement how-to, pricing (says prices are not set) and privacy (30 days, files encrypted, 7-day grace, Drive, logs, locked-PDF passwords); light and dark mode; a header that shows the signed-in user's picture and email on public pages and hides "Upload a file" for them; a collapsible side rail in the workspace; a firms contact form (email link); a design system in `DESIGN.md`. Pages that the code has built but the site still calls "Planned": saved templates, ledger compare and audit ledger. The screens exist and are off by default, so the labels are conservative.

**15.6 Deployment guide.** `deploy/DEPLOYMENT.md` puts the two halves live in order and lists every setting: backend first (the site says files are encrypted, which the encryption release makes true), then the frontend. Decided: frontend on github.io now, custom domain later and manual (the workflow needs an edit and the Google, CORS and Drive-redirect origins change with it); backend on the owner's server; open sign-in; 720-hour retention. Still needed: an HTTPS hostname for the API (a domain or subdomain pointing at the server, with ports 80 and 443 open) and the Google OAuth client with the site's origin. `deploy/RUNBOOK.md` has the step-by-step VM procedure and a list of what has not been verified.

**15.7 Extraction quality work.** The table module was reworked for real statements: one row per transaction including descriptions that wrap over lines, repaired ligatures, negative amounts printed with a plain minus, repeated headers and page furniture dropped, and everything after a trailing text line ignored. It uses geometry only, so scripts behave alike. Known limits: very tight column gutters merge, one table per document, a footer on fewer than 60% of pages can become a row, section headings inside a multi-section statement become rows, a table without a header loses its first row. *(Update 30 Dec 2026: in a table whose first column holds dates, section titles, "Total" lines and opening/closing balance lines now go to the details, and a footer under the last transaction is a detail; the other limits stand. The full list is in `backend/modules/doc_table/README.md`.)*

**15.8 Quality tooling.** A mock core (`npm run mock`) lets the frontend run with no backend, with conventions for locked and failing files; Playwright specs cover the job flow, sessions, security headers and layout; `.github/workflows/backend.yml` runs the layering check, the contract suite (with broken-stub proofs) and the whole backend suite; `pages.yml` runs unit tests, the build and `check:out`, and Playwright beside it without blocking the deploy. Both workflows clone with plain git because the repository uses SHA-256 object ids.

**15.9 Ideas compared but not built.** A comparison with gstextract.com (a GST-invoice-to-Excel product) was discussed as input to question 21. No findings are recorded in the repository and nothing was built from it. Treat any statement about that product as unverified.

**New open questions.** 36. What abuse protection is enough for an open public launch: a CDN or rate limiter in front of the API, and a limit on locked-PDF password attempts (section 16)? 37. When does the custom domain replace github.io, and who edits the workflow, the Google origin, the CORS origin and the Drive redirect when it does?

## 16. Pending items and open gaps (25 December 2026)

From `deploy/DEPLOYMENT.md` (section on what the repository does not provide) and the checks for this version:

1. **Only partly run on a real server.** *(Update 30 Dec 2026: the installer and systemd units were run once on an Oracle VM, the Caddyfile validated and the live checks passed, per the roadmap; the public cutover is open.)* The VM OCR benchmark has not been run; Google sign-in and Google Drive have not been exercised end to end. No automatic backend deployment exists.
2. **No backup script, schedule or tested restore;** the key needs a safe copy apart from backups; snapshots taken before encryption hold files in the clear.
3. **No rate limiting of any kind** (per IP or per user), no limit on attempts against a locked PDF's password, no web application firewall, CDN, fail2ban, CAPTCHA, monitoring, alerting or uptime check. Only the free-demo policy limits use.
4. **Search engines:** no AI-crawler rules in `robots.txt`, no verification file or tag (the sign-in and workspace pages now carry `noindex`), and on a github.io project path crawlers ignore `robots.txt` and the sitemap path.
5. **No structured data, web app manifest, `hreflang` or analytics** (an icon set and `og.png` now exist; a Twitter/X card was not checked). The site is English only. *(Update 30 Dec 2026: analytics and SEO tool choice decided — OpenAnalytics / Cloudflare Web Analytics + OpenSEO; not yet installed, `privacy.md` and `lib/csp.ts` to be updated when wired. See Q38 in section 14.)*
6. **`pages.yml` hard-codes the project base path and does not pass `NEXT_PUBLIC_SITE_ORIGIN`;** a deploy with defaults succeeds but can point at `localhost`. No redirect mechanism for renamed pages; three link lists are hard-coded.
7. **No terms-of-service page.** The privacy page is the only legal page and has not been reviewed for any jurisdiction.
8. **Product gaps:** server-side bank, GST and investment document modules and their checks; payments and prices; trial time cap; OCR of pictures inside Word files; other OCR languages; Tally export (and, for firms, a firm-wide page pool: `docs/firm-service-architecture.md`); S3 storage adapter; Drive party sub-folders; party rename and delete; identity key module; PDF in-document search. (Word input and the document details and images, listed here on 25 Dec, are built.)
9. **Quality gaps:** of 121 public example statements 28 still have extra rows and 15 read wrong (heuristic class), Barclays and Bank of America improved but are not perfect, scans, Hindi and Gujarati are untested on real samples, and the demo export cap (100 rows) is a placeholder. *(Updated 1 Jan 2027: `doc_table` now includes a server-side `running_balance` check on supported bank-statement layouts, `export_xlsx` writes monetary columns as numeric Excel cells `#,##0.00`, and Templates & Compare screens are enabled by default.)*
10. **Uncommitted at the time of writing (25 Dec):** the 720-hour default; it is committed since. Other draft design and plan files for encryption, document details and the deployment guide were untracked then; this was not re-checked.
