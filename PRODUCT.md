# Product

<!-- impeccable:product-schema 1 -->

Status as of 30 December 2026. Every "built" statement below was checked against the code, the tests and the workflows in this repository, not against plans. The PRD (`docs/ca-doc-extractor-prd-v0.5 (1).md`) carries the full requirement history and a status table.

## Platform

web

## Stack

- **Frontend:** Next.js 16 static export (React 19, TypeScript, Tailwind 4, TanStack Query), published to GitHub Pages by `.github/workflows/pages.yml` on pushes to `main` that touch `frontend/`. It has no server of its own and talks only to the core API over HTTPS with a Bearer token (no cookies). It reads `config.json` (`apiBase`, contact address) and the core's `GET /public-config` at runtime, so one build serves any client. A mock core (`npm run mock`) lets it run without the backend. The earlier plan to use Nuxt was dropped. The prototype (single static HTML/CSS, `prototype/`) was only used to approve the look.
- **Backend:** Python 3.12, FastAPI core (identity, files, jobs, SQLite, worker, retention, Google Drive) plus separate HTTP modules behind one versioned contract (`ca-extract/1`): `ocr_liteparse` (LiteParse: PDF text layer, bundled Tesseract OCR, English, Hindi, Gujarati), `doc_table` (rebuilds rows and columns, returns the lines outside the table as details), `export_xlsx` (xlsx, csv, md), `compare_ledger`, `policy_demo` and `policy_plans`. The core never imports a module (a CI check enforces it).
- **Storage:** `core.db` is SQLite encrypted as a whole with SQLCipher, and every stored file is compressed then encrypted with AES-256-GCM. Both keys come from one `FILE_KEY`; no migration of an older, unencrypted database is built. Losing the key loses all data.
- **Hosting:** the frontend stays on github.io for now, with a custom domain as a later manual step. The backend runs on the owner's own small Linux VM (1 GB RAM target, no Docker, no Redis, no database server), set up by hand with `deploy/install_client.sh`, systemd units and Caddy for TLS. Nothing deploys it automatically. The installer was run by hand on an Oracle VM on 29 and 30 December 2026 (alpha, every service reported `ok`; the record is in `docs/jan-release-and-firm-roadmap.md`, not re-checked here); DNS, the Google production switch and the cutover are still open (see Capabilities and Constraints).
- **Tests:** 281 frontend unit and component tests (29 files, all passing when run for this update) plus Playwright end-to-end specs; 1,178 backend tests, of which 1,066 are collected by default (collection was checked, the suite was not re-run). GitHub workflows run the checks only; they do not deploy the backend.

## Users

Everyone who has a document to turn into data, anywhere in the world: accountants and bookkeepers handling monthly client documents, finance teams, small businesses and ordinary individuals. The product is not limited to India and the public site has no India-specific wording. Gujarati, Hindi and English documents are supported today; other languages are added on request through the contact form. Many documents are scanned or phone photos. The job: turn a document into data they can check and correct, then export it.

Sign-in is open to anyone with a Google account (open mode: `ALLOWED_EMAIL_DOMAINS=*`, every user sees only their own jobs, parties and templates). A private firm tenant can instead be limited to a Workspace domain or a list of addresses, and its colleagues share the tenant's jobs and parties.

## Product Purpose

LipiParse turns PDFs and scans into Excel, CSV or Markdown. The user uploads a file, previews it beside the extracted data, edits and searches it, then exports. Success: the user trusts the numbers enough to export without retyping.

Where it stands today: a bank-statement-style table is the one document type that works (one row per transaction, including descriptions that wrap over lines). Invoices and investment statements are planned, not built. The lines outside the table (customer name and address, account number, notes, a footer) are read as "details" by the table module, shown above and below the grid, and written into the Excel file around the table, with the bank's pictures at the top. The user can edit, add and remove those details; they are saved with the rows as one new revision and the Excel export uses the latest revision.

## Positioning

"Seen, not trusted blind." The original sits beside the extracted data, the user can fix any cell, every save is a new revision, and nothing is exported until the user has looked at it. This is the review-first story of the PRD.

What the product can and cannot claim, so copy stays honest:

- The server's table checks are only three: the table has rows, no row has a missing or extra cell, no row is blank. There is no balance check, GSTIN check or totals check on the server. Do not claim any of these publicly.
- The result screen also runs a running-balance check in the browser, but only when exactly one column each is named debit, credit and balance. Its number reader handles lakh and thousands grouping (`2,13,530.00`), currency symbols, CR/DR suffixes and parentheses (checked in `frontend/lib/results.ts`; its tests pass), and it skips any row it cannot read with certainty and shows nothing when the order or the columns are unclear. It is an editor hint, not a verdict, and it is not a basis for a public claim. Reading and fixing the balance column is left to the user, with the original beside it.
- Public copy says stored files are encrypted. It does not name the algorithm, does not name the OCR engine, and does not say what is not encrypted.
- Competitor LedgerConnect owns Tally posting, Recon AI and certifications; LipiParse does not compete on that last mile. A comparison with gstextract.com (GST invoice to Excel) was discussed and is an idea only; nothing is recorded or built from it.

## Operating Context

Preview, edit, search, then export. Jobs belong to a party (a client workspace, optional). History is kept 30 days: files and results are compressed and encrypted on the server, then deleted by a nightly retention run. In open mode every tenant uses the 720-hour (30-day) lifetime, matching the site's "kept for 30 days" (the code default was changed from 24 to 720 hours). The user can switch history off (7-day grace, switching it back on cancels the deletion) or, later, save to their own Google Drive folder `LipiParse/`. Drive is **Planned and unusable**: the code is built, but real Google OAuth and Drive calls have never been run. The core has Drive off by default (`DRIVE_ENABLED`, its endpoints answer 404 `not_available` when off) and the site shows it as "Planned" with no connect, save or Drive column, whatever the service reports; one build switch (`NEXT_PUBLIC_DRIVE=1`, `frontend/lib/config.ts`) brings the screens back. Public copy says "planned" and claims nothing about a working Drive. Password-protected PDFs are opened with the user's password at upload; the password is used in memory only and never stored or logged. The free trial is page-capped (the demo policy, set for the January 2027 alpha and to be revisited after it: 10 lifetime scans per user, 5 pages per scan, 10 scans per IP per UTC day, and a demo export of the first 100 rows with a watermark; the plans policy: a page cap from a config file); there is no time cap. Page packs and an annual plan exist as a policy module, granted by an operator; there is no payment and no price is set. The signed-in app still uses Indian number grouping (`2,13,530.00`), Indian date formats and INR as the default plan currency (a client can set another ISO code). Public pages use none of that.

## Capabilities and Constraints

**Built and working in the code**
- Upload PDF, PNG, JPG or TIFF (10 MB by default, the OCR module accepts up to 20 MB and 50 pages), with an optional party and template. Word (.docx) is also accepted: its text and tables are read directly (no OCR; text inside its pictures is not read, and headers, footers, text boxes and nested tables are not read), its page count is an estimate from a layout of the blocks, and the original is download-only (no Word preview). Old `.doc`, macro-enabled `.docm` and password-protected Word files are refused.
- Reading: the PDF's own text layer, and Tesseract OCR for scans and photos, English, Hindi and Gujarati. The OCRia-nano engine is supported but not pulled, pending the model licence decision.
- Table extraction by geometry only (so the three scripts behave the same), text kept verbatim, no number parsing.
- Result grid (a plain editable table), revisions ("edited by you", revision 1 never overwritten, restore original, stale-edit protection), search inside the job and across history (SQLite full-text, Gujarati and Hindi words stay whole), export to xlsx, csv and md from the latest revision (text-exact cells, formula-injection guard, trial row cap and watermark). The document details above and below the table are editable in the same editor (edit, add, remove) and saved as part of the revision; the Excel file carries them and the bank's pictures, CSV and Markdown stay table only by design.
- Split view of the original (PDF in the browser viewer, images, csv and md previews; anything else is download only), with the row selected in the grid highlighted in text previews.
- History (list, reopen, download the original, delete at once), parties, saved column-mapping templates, Audit Ledger compare of two jobs (matched, only in one, only in the other, amount differs, period mismatch warning only when a document module supplies periods, which the generic table module does not), plans screen with the user's balance.
- Optional screens (Templates, Compare ledgers, Plans) are off unless the service lists them in `public-config.screens`; the example clients leave them off, and the public site still labels templates, ledger compare and audit ledger as "Planned".
- Public site: landing page with a step-by-step walkthrough, sample documents in three scripts, content pages (bank statements, invoices as planned, audit ledger as planned, PDF to Excel, how-to, pricing that says prices are not set, privacy), a firms contact form that opens an email (no server endpoint), light and dark mode, sign-in header that shows the user's picture and email on public pages for a signed-in user and hides "Upload a file" for them, footer line "Built by rdodiya" with Email and (once an address is set in lib/site.ts) LinkedIn links, on every page including the workspace. Site metadata is English only.
- Security: Google ID-token verification on every request, one allowed browser origin (CORS), tenant scoping on every query with cross-tenant tests, CSP set as a meta tag (Pages cannot send headers), no cookies, no document content in logs, API behind Caddy with security headers and zstd/gzip compression.

**In progress**
- Nothing is recorded as in progress. Document details and images (`docs/superpowers/plans/2026-12-25-document-details.md`) are done (all 10 tasks); the one open check is that Excel opens a file with pictures and details without a silent repair prompt, which could not be ruled out. The open work for the January alpha is in `docs/jan-release-and-firm-roadmap.md`.

**Planned, not built**
- Invoice and investment-statement document types with their own checks, and any balance, GSTIN or totals check on the server.
- Saving results to the user's own Google Drive (built but never run end to end; shown as Planned and unusable until it has been tested with real Google calls; background save after export, up to 3 attempts).
- Online payment (Razorpay) and real prices; a free-trial time cap.
- Serving private firms: the options (a tenant on our server, a VM per firm, the firm's own machine), firm-wide page limits (not built: limits are per user today), firm packages and firm sign-in methods are written up in `docs/firm-service-architecture.md`. Nothing there is decided or built; no firm has been contacted, and firms get in touch directly (no firms page).
- An access-key identity module for private clients, a Tally XML file export (a proposal only: see "Tally voucher types and ledger names" in `docs/ledgerconnect-competitor-analysis.md`), partner API, S3-compatible storage adapter (the storage adapter interface exists; only local disk is built), Drive party sub-folders, other OCR languages (a code change plus data files).

**Out of scope:** Tally posting (sending vouchers into Tally, as LedgerConnect's Send to Tally does), Recon AI, ecommerce converters. A Tally XML *file* that the user imports into Tally themselves is a different thing from posting; it is a possible later export, not decided or built. Document types PDF, JPG/PNG/TIFF, Word .docx (read, download-only), csv and md/txt preview; anything else is download-only. PDFs and images are view-only; the user edits the extracted data, not the original.

**Not yet true of the deployment (see `deploy/DEPLOYMENT.md`, section on gaps)**
- The installer, systemd units and Caddyfile were run on one Oracle VM on 29 and 30 December 2026 (alpha; per the roadmap all services came up and the live checks passed), but the public cutover is not done (DNS, Oracle ingress, Google OAuth in production, `apiBase`), and Google sign-in has not been tried end to end. No VM OCR benchmark exists; the only numbers are from a laptop (about 0.6 seconds per page, 166 MB peak).
- No request rate limiting, AI-crawler rules in `robots.txt`, structured data, monitoring or alerting, backup script or tested restore. (An icon set and a social preview image, `og.png`, now exist in `frontend/public/`, and the login and workspace pages carry `noindex`.) On a github.io project path, crawlers ignore `robots.txt` (a custom domain fixes that later).
- An HTTPS hostname for the API is still needed.
- Sample quality: 121 example bank statements from financefileconverter.com (third-party public examples, kept git-ignored in `backend/samples/`, never committed) are run by `backend/ci/run_samples.py`. Classed by the share of rows that carry an amount (a heuristic, not a hand check of every row), 73 read cleanly (was 54), 28 have extra rows (was 45) and 15 read wrong (was 17; some are letters or card statements, not account tables). Five were refused by the reader as "page too large"; that was a reader bug (fixed in e7f9a57), they now return tables, but they are not in the counts above and have not been classed. The two layouts named as wrong in `docs/project-brief-and-storage-options.md` improved and are not perfect: Barclays went from 47 to 30 rows with its balances agreeing on 27 of 27 checked rows, Bank of America from 54 to 35 rows with about nine extra rows left. Opening and closing balance lines now go to the details, not the rows. Real redacted scanned, Hindi and Gujarati statements have not been tested; the example set includes SBI, HDFC, ICICI, Axis, Union Bank of India and UCO samples (public examples, not real client statements).

## Brand Commitments

Name: LipiParse ("Lipi" = script or writing; "parse"). Domain and trademark not yet checked. Drive folder `LipiParse/`. Must read well for Gujarati and Hindi users (Devanagari and Gujarati script must render in the interface; the site loads Noto Sans for both). Footer line: "Built by rdodiya", with Email and LinkedIn links only. The product itself speaks to a worldwide audience.

## Evidence on Hand

No customers, testimonials, ratings or usage numbers exist. Do not fabricate any. No certifications are claimed. A header mark exists; there is no favicon or social image yet. Competitor facts are in `docs/ledgerconnect-competitor-analysis.md` (self-reported, dated 2026-12-19). Accountants agreed to share sample PDFs; a set of 12 bank statements and the 121 public examples above are used locally and are not in the repository. Demo data in the design is plausible and clearly labelled sample. The internal document `docs/project-brief-and-storage-options.md` describes what is and is not encrypted and must not be published.

## Product Principles

1. Show the original next to the data; never ask for trust without evidence on screen.
2. Failures are visible and specific (which row, which check), never a vague error.
3. The user's edits are theirs: revisions, undo to the original, nothing overwritten.
4. Say plainly where files live and for how long.
5. Work for a bookkeeper at month end (dense, fast) and for a first-time individual (clear next step).
6. Claim only what the code does. A check that does not exist is not advertised.

## Accessibility & Inclusion

Indic scripts (Devanagari, Gujarati) must render correctly. Keyboard-operable grid and upload (Tab moves, Enter commits, Escape abandons). Colour never the only signal for a failed check (a mark and text carry it). Motion is CSS only and turns off under `prefers-reduced-motion`. Light and dark modes. A skip link, a collapsible side rail with tooltips, and a menu sheet under 1024 px. Low-end laptops and phone use are likely.
