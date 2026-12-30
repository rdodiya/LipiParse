# LedgerConnect (ledgerconnect.in): competitor analysis

Checked: 19 December 2026 (the Tally voucher notes at the end were added 30 December 2026). Referenced from section 2.1 of `ca-doc-extractor-prd-v0.5 (1).md`.

## 0. How this was gathered, and its limits

- I opened ledgerconnect.in in a browser and clicked **Try Demo Account** and then **Yes, try demo**. The site answered: "Login Failed. Captcha score too low. Please register for a full account." That is bot detection, and I did not try to get around it. **So I did not see the logged-in product screens.**
- Everything below comes from the company's **public pages** (home, pricing, solution pages for bank statement to Tally, invoice scan, GSTR-2A/2B import, audit ledger, Tally Connector, API docs, about). It is self-reported marketing, not a tested product.
- To see the real product, a person should click **Try Demo Account** in a normal browser (the site says "no email or phone required") or start the 7-day free trial. Section 7 lists what to check there.

## 1. Who they are

- LedgerConnect Softwares Private Limited, registered office in Rajkot, Gujarat (also Ahmedabad per the home page). CIN number shows incorporation in 2026, so the company is young, though it claims many customers.
- Self-reported numbers (home page, 19 Dec 2026): 8,443+ customers, 35,093+ bank statements parsed, 125,093+ bank pages parsed, 10+ ecommerce platforms, ratings 4.9 from 565 reviews. The counts rose since the PRD's earlier snapshot (8,435+ customers, 125,037+ pages), so they change; quote the date when citing.
- ISO 27001:2022 and ISO 9001:2015 certificates (links to an about-page section), Cloudflare SSL, Razorpay for payments. A customer review says "Indian hosting" (not stated by the company on the pages I read).
- Contact channels: phone, WhatsApp, email, Google Meet, AnyDesk support sessions.

## 2. What the product does (features)

The positioning line: "From bank, ecommerce, and invoices to Tally Prime and Miracle", AI accounting automation for Indian CAs. The core idea is **review first, then post**: nothing goes into the books until the accountant approves it.

| Module | Input | What it does | Output |
|---|---|---|---|
| **Bank statement** | PDF, scanned PDF, phone photo or passbook image (OCR), Excel, CSV; many password-protected PDFs; savings, OD/CC, credit card, loan accounts | Extracts rows into a grid to sort, filter and reconcile; balance and completeness checks; **Recon AI** groups similar narrations and suggests ledgers; custom rules ("narration contains X goes to ledger Y") so repeat clients get faster | Miracle Excel, Tally XML, Excel/CSV, or **Send to Tally** |
| **Ecommerce** | Sales and return reports from 10+ marketplaces (Amazon, Flipkart, Meesho, Myntra and more) | Converts settlements; pre-send summary (sales vs returns, sync status, new products); reconciliation; TCS vs GSTR-2A verify | Tally, Miracle |
| **Sales / purchase invoices (Invoice Scan)** | Digital PDF, WhatsApp/camera photo, scanned PDF, Excel; four voucher types: sales, sales return, purchase, purchase return | Reads party, invoice number, taxable value, HSN, GST lines; each file is its own job under a GST-registered party; review screen; does **not** generate IRN/e-invoices | Miracle Excel, Tally XML, Send to Tally |
| **GSTR-2A / 2B import** | The portal file downloaded from the GST portal | Imports into the purchase path, review, creates purchase vouchers; does **not** file returns | Tally, Miracle |
| **Audit Ledger** | Two ledger PDFs (ours and the other party's), Miracle layouts and Tally ledger PDFs | Aligns by date and amount; buckets: reconciled, only in ledger 1, only in ledger 2, amount differs; period-mismatch protection; job history. Free on trial, custom and master plans | Comparison report |
| **Tally Connector** | Windows app on the same PC as Tally Prime, sign in once | Approved vouchers post from the browser into the open Tally company; automatic master sync for bank batches. States it is not an official Tally product | Direct posting |
| **Miracle Connector** | Miracle profiles and ledgers | Excel profiles and import | Miracle |
| **Other** | | Loan CMA data, PDF tools (details not seen), free GST calculators, party/company management (merge with a Tally company), job history, partner/distributor and referral programs | |
| **API** | | Public API docs for Authentication, Bank and Sales-Purchase endpoints; sandbox credentials on request ("Get API Access" / "API Partner") | |

Bank coverage claimed: all Indian banks, including SBI, HDFC, ICICI, Axis, Kotak, PNB, Bank of Baroda, Canara, Union, IDFC FIRST, Yes, Federal, IDBI and co-operative/regional banks; layouts are detected from headers and columns rather than one template per bank.

## 3. The user journey (from their steps)

1. Register or log in, create a **party** (a client), optionally merge or sync with a Tally company.
2. Upload the file as the client sent it.
3. Wait for the read (they say "plan minutes, not instant posting").
4. Review the extracted grid; Recon AI suggests ledgers; fix exceptions; validate totals.
5. Approve, then post to Tally (Connector) or download Tally XML / Miracle Excel.

Support is part of the offer: phone, Google Meet and AnyDesk sessions.

## 4. Business model

| Item | What the site says |
|---|---|
| Free trial | 7 days, no card, 25 PDF pages, unlimited parties |
| Unlimited plan | ₹4,000 per year (₹6,000 struck through, "33% off"), also 2 and 3 year options (₹10,800 for 3 years in the banner); excl. GST; monthly option exists; includes unlimited parties, bank statements, sales/purchase, ecommerce and reconciliation, PDF tools, audit ledgers, early access; 10-day money-back |
| Customize plan | From ₹1,000 (excl. GST), 4 months validity, you set the PDF page count; limited bank, invoices, PDF tools, audit ledger; unlimited ecommerce; 7-day money-back |
| Page packs | 500 pages ₹250, 1,000 pages ₹400, 5,000 pages ₹1,500 |
| Firm pricing | "Talk to us about firm pricing" |
| Growth channels | Refer and Earn, Partner/Distributor program, API partner program, YouTube how-to videos, long SEO pages per bank and per workflow, blog |
| Quality claims | ISO certificates, 565 reviews (4.9), "Indian hosting" (from a review) |

What I take from this (my reading, not their words):
- **Very low price per year, almost no friction.** ₹4,000 a year for unlimited use undercuts the ₹399 to ₹999 per month converters in the PRD. Winning on price alone is unrealistic.
- **The value is the last mile**, not extraction: Recon AI ledger mapping, Tally posting and Miracle export. Extraction is the commodity part.
- **Distribution is a machine:** SEO pages for every bank and workflow, video demos, reseller/partner and referral programs.
- **Gujarat-rooted.** Same region and customer type as our target CAs (Tally and Miracle users).

## 5. How it compares with the PRD (v0.5)

| Topic | LedgerConnect | Our PRD |
|---|---|---|
| Core job | Accounting entry automation to Tally/Miracle | PDF/Doc to Excel, PDF to Markdown, with later validated types |
| Differentiator | Recon AI, Tally Connector, review-before-post | Not yet decided (open question 13 and 21) |
| Price | ₹4,000/year unlimited | Not set (open question 12) |
| Trust | ISO 27001/9001, 565 reviews | None yet |
| Generic conversion | PDF tools exist (not examined); no PDF to Markdown seen on pages I read | PDF to Markdown is in the first release |
| Languages | Not stated; I saw no Gujarati/Hindi claim | Gujarati/Hindi is a candidate gap |
| Deployment | Cloud only; Windows connector | Cloud, later on-premises with the same modules |

## 6. Implications for our product

1. **Do not build "a cheaper Tally converter".** They own that, and their price is hard to beat. If we enter the bank/invoice area, we need a reason to switch that they do not have.
2. **Candidate gaps to test** (unverified; check with accountants): poor scans and phone photos; Gujarati and Hindi documents; "checked, not guessed" validation shown to the user; documents kept on the client's premises (their model is cloud-only); PDF to Markdown and other non-accounting conversions; a client who does not use Tally or Miracle.
3. **Copy what is clearly working:** review-before-posting as the trust story; parties per client; each file as its own job; password-protected PDFs; per-job history; page packs plus an annual plan; trial with a page cap instead of a time cap only; SEO pages per bank/document type; how-to videos.
4. **Our modular design is a fit** for a Tally/Miracle export added later as an `export` module, but it should not be the first thing built.
5. **Do not rely on their statistics.** They are self-reported and change.

## 7. To verify by using the product (needs a human with a normal browser)

- Open **Try Demo Account** and note: sample data, what is blocked (downloads), page and job limits, the grid layout, the Recon AI screen, the export dialog.
- Upload a bad scan, a Gujarati or Hindi sample, and a password-protected PDF (use non-confidential documents) and record the result.
- Time a real job (they say "minutes").
- Check what **PDF tools** include, and whether any output is Markdown.
- Read the privacy page for retention and deletion periods and hosting location (not read in this pass).
- Ask three accountants: why they chose LedgerConnect or why they would not.

## 8. Sources (all public pages, read 19 Dec 2026)

ledgerconnect.in (home), /pricing, /solutions/bank-statement-to-tally, /solutions/invoice-scan, /solutions/import-gstr-2a-2b, /solutions/audit-ledger, /solutions/tally-connector, /api-docs, /about-us. Screenshots of the blocked demo attempt were saved in the session scratchpad only, not in this folder.

## Tally voucher types and ledger names (competitors, from public pages read 30 Dec 2026)

Added 30 Dec 2026 for the Tally export decision (roadmap section 3C). Only what two competitors' public pages say is recorded; nothing here was tested, and the logged-in products were not seen.

**Doxify** (doxify.in, "Bank statement to Tally" page):
- Exports Tally XML with **Payment and Receipt vouchers**, for Tally Prime and Tally ERP, plus CSV and Excel (columns Date, Narration, Debit, Credit, Balance).
- The user reviews each transaction and **replaces the ledger assignment** before export.
- Digital bank-issued PDFs only: scanned images and photographed statements are **not** supported. One to 100 pages per statement.
- 20 free pages after signup (the page says for 10 days, no card).

**LedgerConnect** (ledgerconnect.in):
- Bank statements to Tally XML, Miracle Excel, Excel/CSV, or Send to Tally through the Tally Connector (the reviewed vouchers go into the open Tally company, or the user downloads the XML and imports it).
- **Recon AI** groups similar narrations and suggests a ledger, which the accountant applies to all of them in one click; custom rules (narration contains X, ledger Y, optionally with an amount range).
- For invoices the four voucher types are sales, sales return, purchase and purchase return.
- The public pages read **do not state the bank-statement voucher types** (Payment, Receipt, Contra, Journal) **or how the bank ledger and any suspense ledger are named**.
- Also on that page: LedgerConnect describes TallyPrime's own bank statement import (Excel/CSV, and digital PDFs through "Docs by Ira"; scans and photos not supported) and says Tally creates vouchers from Bank Reconciliation as optional vouchers. That is LedgerConnect's description of Tally, not checked against Tally's own help pages.

**Unknown for both** (not stated on the pages read, so not to be assumed):
- How Contra (bank to bank or cash) and Journal entries are handled.
- How the bank ledger name and the default or suspense ledger for an unassigned row are chosen.
- Narration length limits in the XML.
- GUID and duplicate handling when the same file is imported twice.

These must be confirmed with a CA and a real import into Tally Prime before anything is built.

**Implication (a proposal, not decided and not built).** A minimal LipiParse Tally XML export would write one **Payment** voucher for each row with an amount in the debit (withdrawal) column and one **Receipt** voucher for each row in the credit (deposit) column, with a **bank ledger name the user sets** and a **default party or suspense ledger** that the user can change per row in the editor. The items on the unknown list (Contra, Journal, duplicates, narration length) would be left out of a first version or settled with the CA first. This does not conflict with the product's scope: PRODUCT.md says Tally posting is out of scope, and that means sending vouchers into Tally the way LedgerConnect's Tally Connector does. An XML **file** that the user imports into Tally on their own is a different, smaller thing; it is the only form considered here.

Sources: doxify.in (home and the Bank Statement to Tally page, including its FAQ), ledgerconnect.in/solutions/bank-statement-to-tally and the pages in section 8, read 30 Dec 2026.
