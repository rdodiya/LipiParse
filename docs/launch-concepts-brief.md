# LipiParse Public Launch, Pricing, SEO & Dual-Model Strategy

* **Author:** rdodiya
* **Date:** 2026-12-30
* **Status:** Step 1 — Initial research & stress-test brief (pre-Goldfish review)

## Overview

LipiParse currently has a working modular backend (`core`, `worker`, `ocr_liteparse`, `doc_table`, `export_xlsx`, `compare_ledger`, `policy_demo`, `policy_plans`), encrypted file and SQLite storage (`FILE_KEY`), and a Next.js static export frontend.

The planned business spans two models at once:
1. **Public international SaaS** — Google sign-in free trial, paid subscriptions / page packs, hosted on its own backend.
2. **Private on-premises CA firm deployments** — firm-hosted copy of the same `core` and extraction modules under an annual plan, with some form of license or quota check.

This brief checks what the repository actually supports today, compares three named competitors, lists pre-launch checks (SEO, analytics, bot/AI-agent visibility, Google indexing, security/ops, legal), drafts initial pricing ranges, and highlights the biggest contradictions to resolve before spending money on a domain, payments, or outreach.

---

## 1. Critique First: What Is Not Ready Today (Verified Against Repo)

| Area | Current repo reality | Risk if launched publicly now |
|---|---|---|
| **Deployment only partly exercised** | `deploy/install_client.sh` and the systemd units were run once on a Linux VM on 29-30 Dec 2026 (see the roadmap). Google sign-in end-to-end, the public cutover (DNS, HTTPS hostname, OAuth in production) and backup/restore have not been done (`PRODUCT.md`, `deploy/DEPLOYMENT.md`). | Outages or lost data on first external users. |
| **Extraction & export gaps** | Of 121 public example bank statements (run locally), 73 read cleanly, 28 have extra rows and 15 read wrong, by the share of rows carrying an amount (a heuristic, see the roadmap); the two layouts once named as failing (Barclays, Bank of America) improved but are not perfect. Hindi, Gujarati, and scanned samples are untested on real files. *(Updated 1 Jan 2027: `export_xlsx` now writes monetary columns as native Excel numbers `#,##0.00`.)* | First paying users churn during trial if real scanned/Indic accuracy is not verified first. |
| **Missing server-side checks** | No GSTIN or invoice totals check on the server. *(Updated 1 Jan 2027: `doc_table` now runs a deterministic `Decimal` server-side `running_balance` check on supported bank-statement layouts.)* | Cannot claim GSTIN or invoice totals verification yet. |
| **Billing & licensing missing** | `policy_plans` has no payment gateway (grants happen only via loopback `POST /grant`). **No remote API-key/license check exists** for on-prem firm installs. | Cannot accept self-serve payments or enforce remote firm limits without building new code. |
| **Abuse & ops gaps** | Single ~1 GB RAM VM, single OCR worker, no request rate limiting, no WAF/CDN, no fail2ban, no uptime alerts, no automated backup script or tested restore (`deploy/DEPLOYMENT.md` §4.3, §5). | One script or large burst knocks the server offline. |
| **Privacy promise vs tracking** | `frontend/content/privacy.md` states *"LipiParse sets no cookies and has no analytics or advertising."* `frontend/lib/csp.ts` blocks third-party scripts and `connect-src` hosts. | Adding GA4/PostHog/Hotjar silently breaks your own privacy statement and gets blocked by CSP. |
| **Legal drafts** | `privacy.md` and `terms.md` have no legal entity name, address, governing law, processor/controller clauses, GDPR/DPDP rights, or retention rule for `policy_demo` IP/account rows (nothing deletes them). | Liability exposure for international / EU / UK users handling financial data. |
| **Static config placeholders** | `frontend/public/config.json` still has placeholder `localhost` / personal-email values. `frontend/lib/site.ts` defaults to the GitHub Pages origin. | Built site cannot reach production API until updated and redeployed. |
| **Search & AI crawler gaps** | `app/robots.ts` has no AI-crawler rules and is ignored on `github.io/<repo>/`. No JSON-LD structured data, no `llms.txt`, no Search Console verification tag/file, no `hreflang` (English site only). | Weak organic and AI-agent discovery after domain launch. |

---

## 2. Competitor Comparison (Verified Public Pages)

| Dimension | LedgerConnect (`ledgerconnect.in`) | Doxify (`doxify.in`) | FinanceFileConverter (`financefileconverter.com`) | LipiParse (today) |
|---|---|---|---|---|
| **Primary audience** | Indian CAs (Tally/Miracle) | Indian CAs (Tally Prime/ERP) | International bookkeepers & SMBs | General worldwide + CAs (English, Hindi, Gujarati) |
| **Key input** | PDF, scan, photo, Excel/CSV, invoices, GST 2A/2B, ecommerce | Digital PDF, password-protected PDF/Excel | PDF, CSV, QBO, OFX, QIF, XLSX, IIF, QFX, Tally XML | PDF, PNG/JPG/TIFF (10 MB, 50 pg OCR cap), password PDF, Word `.docx` (text and tables, no OCR) |
| **Key output** | Tally XML, Tally Connector, Miracle Excel, Excel/CSV | Tally XML, Excel, CSV | QBO, OFX, QIF, IIF, QFX, CSV, XLSX, Tally XML | **XLSX, CSV, Markdown** |
| **Key workflow** | Recon AI ledger mapping, balance checks, direct Tally push | Template-free extract, pre-import review, ledger replace | Batch convert (up to 10 PDFs), multi-currency, quick import | **Side-by-side original preview, inline edit, revision history, search** |
| **Free tier** | 7 days, 25 PDF pages, no card | 20–100 free pages on signup | Limited free allowance | Google sign-in, `policy_demo` (10 scans, 5 pg/scan, 10/IP/day) |
| **Paid pricing** | **₹4,000/yr unlimited** (+GST); ₹700 custom (4 mo); 500 pg ₹250 / 1,000 pg ₹400 / 5,000 pg ₹1,500 | Volume-based Starter/higher plans (100+ pg/yr, shown in app) | From **~$21/mo** (~500 pg/mo, ~20% annual discount) | **Not set / no payment integration** |
| **Trust signals** | ISO 27001/9001, 565 reviews (4.9), WhatsApp/AnyDesk support (self-reported) | Trustpilot, Capterra listings, YouTube demos | Encryption messaging, auto-delete after conversion | Encrypted files & DB (SQLCipher + AES-256-GCM), 30-day delete, local-only OCR |
| **On-prem option** | Cloud only (local Tally Connector) | Cloud only | Cloud only | **Architecture supports private VM/on-prem** |

### Contradictions in Positioning
- **Do not fight LedgerConnect on price in India:** ₹4,000/yr (~$48/yr) for unlimited bank statements + invoices + Tally Connector cannot be beaten by a solo builder on price alone.
- **Do not claim parity with FinanceFileConverter without accounting formats:** International bookkeepers pay $21/mo for **QBO, OFX, QIF, and Xero-ready CSV**, not generic Excel with text-typed amounts.
- **What actually differentiates LipiParse today:**
  1. **Indic OCR + clean review UI:** Gujarati, Hindi, and English scanned/phone-photo statements with side-by-side original and full edit history.
  2. **Zero external OCR calls / encrypted single-VM footprint:** Practical for privacy-sensitive CA firms that refuse cloud-only tools.
  3. **PDF → Markdown output:** Useful for AI/LLM workflows and non-accounting users (neither LedgerConnect nor Doxify highlights this).

---

## 3. Preliminary Pricing Hypotheses (To Stress-Test, Not Final)

Because the Indian CA market (~$4/mo effective at LedgerConnect) and international market (~$21/mo at FinanceFileConverter) differ by **5x+**, a single flat price either leaves money on the table internationally or prices out India.

### Option A — Public SaaS (USD primary for international, INR via checkout if India is enabled)
- **Free tier (Google sign-in):** 15–25 total lifetime pages (matches LedgerConnect/Doxify trial usefulness better than the earlier demo of 2 scans × 3 pages = 6 pages; the January alpha demo is 10 lifetime scans of up to 5 pages, so up to 50 pages, and is to be revisited after January), watermarked/limited export row count optional, no card.
- **Pay-as-you-go page packs (never expire or 12-month expiry):**
  - International: e.g., $9 for 200 pages / $19 for 500 pages / $39 for 1,500 pages
  - India (if localized): e.g., ₹299 for 500 pages / ₹499 for 1,000 pages / ₹1,499 for 5,000 pages (aligned with LedgerConnect top-up packs)
- **Monthly / Annual Subscription (once Excel numbers + accuracy + payments are ready):**
  - Starter: ~$12/mo (300 pages/mo) or ~$99/yr (save ~30%)
  - Pro: ~$24/mo (1,000 pages/mo) or ~$199/yr — positioned below/at FinanceFileConverter ($21/mo) once CSV/OFX/QBO or batch upload exists.

### Option B — Private CA Firm Deployment (Annual B2B License)
- **Setup fee + annual license** (keeps solo support sustainable; avoids low-margin installs):
  - e.g., ₹18,000–₹36,000/year (or $300–$600/year international) for 1 firm VM, up to X staff accounts / annual page tier, manual updates or quarterly maintenance.
  - Options (tenant on our cloud, VM per firm, firm's own machine), firm-wide limits, packages and sign-in methods are in [`firm-service-architecture.md`](firm-service-architecture.md); none is decided or built.
  - Only sell this to firms **with a hard data-residency/on-prem requirement** — otherwise steer them to a private tenant on your managed cloud (`ALLOWED_EMAIL_DOMAINS=firm.com`).

> **Note on payments for international + India:** Stripe (for global cards/USD) is invite-only/limited for new Indian entities; Paddle or Lemon Squeezy (Merchant of Record) handles global VAT/GST/sales tax compliance automatically at ~5% fee; Razorpay covers INR/UPI for India. Do **not** build two gateways before validating demand on one.

---

## 4. Technical Check: On-Prem License / API-Key Check Contradiction

The stated plan says: *"CA firms have their own backend with some api or key check for subscription and page scan limitations."*

- **Problem:** Calling home to your SaaS API on every scan creates a contradiction:
  1. Firms buy on-prem specifically so documents/ops stay independent and private.
  2. If your single ~1 GB VM goes down or hits maintenance, every paying firm's scanner breaks.
- **Alternative 1 (Simpler for first 1–5 firms — YAGNI):** Annual contract + `policy_plans` YAML configured on install, no phone-home DRM. Spend engineering time on extraction accuracy instead of anti-piracy for firms you onboard by hand.
- **Alternative 2 (Offline signed license token, later):** Issue an Ed25519-signed license file containing `{client_id, expires_at, max_pages_per_month, max_users}` embedded in `core.env`. The firm's backend verifies the signature locally with zero outbound network call; renewal = sending a new license string.

---

## 5. Complete Pre-Launch Checklist (Domain, SEO, Analytics, Bots, AI Search, Security)

### A. Domain, Hosting & Backend Cutover
- [x] Buy domain and add DNS records: `A` record for `api.<domain>` → `<vm-public-ip>` (Cloudflare proxied) and `CNAME` for `<domain>` → GitHub Pages (DNS only).
- [x] Open cloud firewall / security-list ingress TCP **80 & 443** (plus optional UDP **443**).
- [ ] Set `GOOGLE_CLIENT_ID` on the VM, back up `FILE_KEY` off-server, run `sudo sh deploy/install_client.sh <client-dir>`, configure Caddy for the final `<api-host>` (with Cloudflare `trusted_proxies` and SSL mode **Full (strict)**), reload Caddy, and verify `/status`, `/public-config`, `403 forbidden_origin`, `401 unauthorized`, and `413` oversize check (`deploy/RUNBOOK.md` §11).
- [x] Put **Cloudflare** proxy in front of `<api-host>` (still configure WAF/rate-limiting rules and bot/crawler logs).
- [ ] Update `frontend/public/config.json` (`apiBase`, `contactEmail`), GitHub var `NEXT_PUBLIC_API_ORIGIN`, `pages.yml` (`NEXT_PUBLIC_BASE_PATH=""`, `NEXT_PUBLIC_SITE_ORIGIN="https://<domain>"`), `CORS_ORIGIN`, and Google OAuth origin (plus publish consent screen out of "Testing").
- [ ] Replace any personal email with a role email (`<contact-email>`) across `config.json`, `terms.md`, `privacy.md`, and Google OAuth consent screen.
- [ ] Set up automated encrypted off-VM backup of `core.db` (+ `-wal`/`-shm`) and run one test restore; add an external uptime check on `https://api.<domain>/status` (e.g., UptimeRobot / BetterStack free tier).
- [ ] Fix `policy_demo` IP-row retention gap (add periodic pruning or state retention period in `privacy.md`).

### B. SEO & Google Indexing
- [ ] **Verify root `robots.txt` & `sitemap.xml`:** Once on custom domain, confirm `https://<domain>/robots.txt` and `/sitemap.xml` serve at root with 200. Remove `Disallow` on `/login/` and `/workspace/` (or rely on `<meta name="robots" content="noindex, nofollow">`) so crawlers can actually read `noindex` (`DEPLOYMENT.md` §4.2).
- [ ] **Google Search Console:** Add Domain property (DNS TXT record), submit `https://<domain>/sitemap.xml`, request indexing for `/`, `/bank-statements/`, `/convert/pdf-to-excel/`, `/how-to/bank-statement-to-excel/`.
- [ ] **Bing Webmaster Tools:** Import from Search Console (ChatGPT Search and Copilot heavily rely on Bing's index).
- [ ] **Structured Data (JSON-LD):** Add `SoftwareApplication` (with accurate offers/OS/category — no fake ratings), `FAQPage` (on how-to / landing), and `Organization` schemas.
- [ ] **Content pages that actually convert (programmatic SEO, built honestly):**
  - International: *"PDF bank statement to Excel"*, *"scanned bank statement to Excel"*, *"PDF to Markdown converter for finance"*, *"Chase / HSBC / Barclays / Revolut bank statement to Excel"* (only test & claim formats you actually parse).
  - Regional wedge: *"Gujarati bank statement OCR to Excel"*, *"Hindi scanned PDF to Excel"*, *"SBI / HDFC / ICICI / BoB statement to Excel"*.
- [ ] **Link previews:** Test `/` on OpenGraph checkers (`og.png`, title, description, canonical, favicon, `apple-touch-icon`).
- [ ] **Core Web Vitals / Lighthouse:** Mobile + desktop pass on `/` and `/login/` after fonts/assets load.

#### Per-bank pages: plan

Status 1 Jan 2027: **Original ICICI, SBI, Bank of Baroda, HDFC, and PNB bank statements are added** (`frontend/content/banks/icici-bank.md`, `sbi.md`, `bank-of-baroda.md`, `hdfc-bank.md`, `pnb.md`), verified end-to-end against exported Excel files; a general sharemarket Profit & Loss report was also tested (general page to be added later), and other bank statements will be added in future updates.

**Rule.** A bank gets a page **only if statements from that bank were actually run through LipiParse and the rows were checked by hand against the original and found correct.** The sample runner's class is a screen, not that check. No page for a bank we have not run, and no claim about a bank's layout we have not seen.

**Candidates today.** Source: `backend/ci/run_samples.py` on the 121 public example statements from financefileconverter.com (third-party, git-ignored, run on 30 Dec 2026). The `ok` class means at least 95% of the rows carry an amount; it says nothing about whether every cell is in the right column, so each name below is a candidate until a person has compared its rows with the original.

- First candidates (45: `ok`, at least 95% of rows dated, at least 10 rows): absa, ally-bank, axis-bank, becu, capitec, cash-app, chase, chime, citizens-bank, comerica, commbank, desjardins, deutsche-bank, eq-bank, fidelity-bank, go2bank, gotyme-bank, great-southern-bank, halifax, hdfc-bank, huntington-bank, icici-bank, ing, keybank, lloyds, m-and-t-bank, monzo, navy-federal, ncba, netspend, pnc-bank, revolut, sbi, schwab, simplii-financial, standard-chartered, starling-bank, synovus, uco-bank, unicredit, union-bank-of-india, usaa, webster-bank, westpac, zenith.
- Weaker (the other 28 `ok`: fewer than 10 rows, or fewer than 95% of rows dated because the date is printed once a day or some lines have none, and in a few a merged "paid in / withdrawn" column; read the sample before deciding): anz, atb-financial, barclays, bpi, capital-one-bank, cibc, citi-bank, dcu, first-citizens, first-direct, fnb, found, heritage-bank, ibc-bank, ifast-global-bank, kbc-bank, marcus, natwest, optum-bank, prosperity-bank, royal-bank-of-scotland, scotiabank, sofi, suncorp, ulster-bank, varo, virgin-money, wells-fargo-bank.
- Not candidates: the 28 `extra rows` (including Bank of America) and the 15 `wrong layout` samples, and the five that the reader used to refuse (now read, not yet classed).
- **Indian banks.** The 121 examples include SBI, HDFC Bank, ICICI Bank, Axis Bank, Union Bank of India and UCO Bank (all six are in the first candidates) and a Citi (INR) statement. **None of SBI, HDFC, ICICI, Axis, Bank of Baroda, Kotak, PNB, Canara, Union, Yes Bank or IndusInd is verified with a real client statement**, and the example set has no Bank of Baroda, Kotak, PNB, Canara, Yes Bank or IndusInd sample at all. Indian bank pages wait for redacted real statements from the accountants who agreed to share them (also the Gujarati, Hindi and scanned cases, which are untested).

**Page template** (a Markdown file in `frontend/content/` with the existing front matter: `title`, `description`, `cta`, `ctaHref`, `status`):
1. What the statement looks like: the columns as printed, and the layout quirks seen in our run (two-line headers, a date shown once per day, a running balance, a details block above the table).
2. Where to download it: only what the bank's own help page says, with a link to that page; never a guess at menu names.
3. What LipiParse extracts from it: the columns, the rows, the details above and below, from the run we did; say whether the statement was a digital PDF or a scan.
4. Honest limits for that bank: what the run got wrong (extra rows, a merged column, a balance line), that there is no server-side balance check, and that the user reviews and fixes cells before export.
5. Before and after: only from a redacted statement or a public specimen we have the right to show (the 121 examples are third-party files; check their terms before showing any). Label it as sample data.
6. No ratings, testimonials, user counts, logos implying endorsement, or "trusted by". A bank's name is used only to say which statements the page is about.

**Guard rails.** No doorway or thin pages: a page that would differ from the generic bank statements page only by the bank's name is not written. Do not generate pages from the list; write one when its run, its quirks and its limits exist. Ship a few (for example three to five) and see what Search Console reports before writing more; this is a suggestion, not a measured number. Do not publish before the custom domain is live (on a `github.io` project path crawlers ignore `robots.txt`; see section A).

**Wiring (later).** `frontend/app/sitemap.ts` lists every Markdown file under `frontend/content/`, so a new page enters the sitemap with no code change; link each page from `bank-statements.md` and the how-to. JSON-LD (`SoftwareApplication`, `FAQPage`) comes with the structured-data item above, and only with facts that are on the page (no rating fields).

### C. AI Search / Agent Visibility ("Top Agent Search")
- [ ] **Explicit `robots.txt` policy for AI crawlers** (`app/robots.ts`): Decide separately between **search/citation bots** (allow if you want citations in AI answers: `OAI-SearchBot`, `Claude-SearchBot`, `PerplexityBot`, `Applebot`) vs **bulk training scrapers** (`GPTBot`, `ClaudeBot`, `Google-Extended`, `CCBot`). Note `robots.txt` is voluntary; real enforcement requires Cloudflare WAF rules.
- [ ] **Add `/llms.txt`** (optional plain-Markdown summary at site root): Concise factual description of what LipiParse does, supported inputs/outputs/languages, privacy model, pricing status, and links to key pages. Low effort, helps LLM retrieval tools read accurate facts instead of hallucinating features.
- [ ] **Keep copy concrete & citable:** Clear comparison tables, plain FAQ answers, real sample input/output descriptions, honest limitations (no inflated claims — LLMs penalize thin marketing fluff or copy contradicted across pages).
- [ ] **Off-site mentions for both Google and AI search:** Listings on Product Hunt, AlternativeTo, G2/Capterra/Trustpilot (once you have real users), GitHub README/landing backlink, Reddit/HN launch posts (transparently sharing what works and what does not).

### D. User Tracking, Analytics & Bot/Agent Tracking (Updated 30 Dec 2026)
- **Selected direction (added to PRD Q38):**
  - **OpenAnalytics (`every-app/open-analytics`, `everyapp.com/docs/apps/analytics`):** Cookie-free, no stored IPs or raw user agents, daily-rotated hashed visitor counts, ~3 KB tracker with goals, funnels, custom events, live view, AI-assistant referral sources, and bot filtering. Runs on **EveryApp (Cloudflare Workers/D1, $5/mo plan)** — zero load on the ~1 GB VM.
  - **Cloudflare Web Analytics:** Free cookie-less edge analytics (no Workers plan needed). Avoid running both OpenAnalytics and Cloudflare Web Analytics for identical pageviews unless you specifically want both dashboards.
  - **OpenSEO (`every-app/open-seo`, MIT):** Internal **operator** tool (keyword research, rank tracking, backlinks, site audits, **AI Visibility**, MCP server) powered by a pay-as-you-go **DataForSEO API key**. Visitors never load it (zero `privacy.md` or CSP impact). Host on EveryApp/Cloudflare or a separate machine — **not** via Docker on the ~1 GB VM.
- **Required updates when adding the analytics tag (not before):**
  - Add the analytics endpoint/script origin to `frontend/lib/csp.ts` (`script-src` and `connect-src`).
  - Update `frontend/content/privacy.md` in the same commit to replace *"no analytics"* with exact facts (cookie-free, no stored IP/raw UA, city-level location, provider name, link to docs).
- **Bot & AI-agent *tracking* gap:** OpenAnalytics *filters* bots rather than logging crawler traffic. Track `Googlebot`, `Bingbot`, `OAI-SearchBot`, `GPTBot`, `ClaudeBot`, and `PerplexityBot` using **Cloudflare edge logs/analytics** or parsing Caddy's JSON access log (`/var/log/caddy/lipiparse-access.log`). For API usage counters, keep job created/done/failed/limit-hit counts without document content.

### E. Marketing & Reaching CA Firms (India + International)
- [ ] **Before cold outreach:** Finish the sample layouts (the two named ones are improved, not fixed; 28 of 121 examples still have extra rows and 15 read wrong) + Excel numeric formatting + verify 3–5 real redacted Gujarati/Hindi/scanned statements. Sending a CA firm a tool that misreads their first PDF burns that lead permanently.
- [ ] **Direct CA outreach (India, starting local Gujarat network):** Offer free concierge processing of 1 redacted messy scan or passbook photo + a 3-minute recorded demo video (Loom/YouTube). Ask *specifically* whether they need Tally XML/Excel format or plain Excel — that reveals whether you must build a Tally export module.
- [ ] **International bookkeepers:** Focus on niches underserved by LedgerConnect/Doxify — multilingual/scanned PDFs, privacy-first encrypted review, and PDF → Markdown / clean CSV. Share short real side-by-side before/after demos on LinkedIn, bookkeeping forums, and accounting software communities (QuickBooks/Xero groups only after adding compatible CSV column headers).
- [ ] **Trust blockers to solve honestly:** Publish a clear "How encryption & 30-day deletion work" page, a sample redacted PDF walkthrough users can test without uploading private data, and collect 5–10 genuine pilot testimonials (never fabricate numbers or badges).

---

## 6. Goals vs. Non-Goals (Draft — To Refine With Author)

* **Pending confirmation in Step 1 clarification.**

## Alternatives Weighed (Initial)

* **Phone-home license API check on every scan for on-prem firms:** Introduces a runtime dependency on the solo VM and contradicts the on-prem privacy pitch. Offline Ed25519-signed license token (or contract-only `policy_plans` for the first 1–5 firms) avoids both issues.
* **Competing directly on LedgerConnect's ₹4,000/yr unlimited Tally pricing:** Uneconomic for a solo builder without Tally Connector, Recon AI, or GST 2A/2B features.
* **Launching full GA4 + session replay while keeping current `privacy.md`:** Directly contradicts the published policy and is blocked by `lib/csp.ts`.

## Open Questions for Step 1 Clarification

See chat response for the open-ended questions to lock the anchored hypothesis before triggering Goldfish review.
