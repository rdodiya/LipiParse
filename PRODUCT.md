# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Prototype: single static HTML/CSS (user choice, 2026-12-19), to approve the look. Production target per `docs/superpowers/plans/2026-12-19-lipiparse-frontend.md`: Next.js static export on GitHub Pages.

## Users

CA firms and bookkeepers handling monthly client documents in India; finance-management firms; and ordinary individual users with documents to convert (stated by the owner, 2026-12-19; the PRD had listed individuals as not targeted, so treat that as superseded). Many documents are Gujarati or Hindi, scanned, or phone photos. The job: turn a document into data they can check and correct, then export it.

## Product Purpose

LipiParse turns PDFs, scans and Word documents into checked Excel, CSV or Markdown. The user uploads a file, previews it beside the extracted data, edits and searches it, then exports. Success: the user trusts the numbers enough to export without retyping.

## Positioning

ASSUMPTION (owner did not pick one; PRD's own review-first story): "Checked, not guessed." The original sits beside the extracted data, built-in checks (running balance, GSTIN, totals) show per row, and nothing is exported until the user has reviewed it. Competitor LedgerConnect owns Tally posting, Recon AI and certifications; LipiParse does not compete on that last mile.

## Operating Context

Preview, edit, search, then export. Jobs belong to a party (a client workspace). History kept 30 days compressed on the server; user can switch history off (7-day grace) or save to their own Google Drive folder `LipiParse/`. Password-protected bank PDFs are common. Free trial is page-capped; page packs and an annual plan come later. Hosted frontend on GitHub Pages; API on a separate VM.

## Capabilities and Constraints

First release: PDF to Excel, Doc to Excel, PDF to Markdown. Later: bank statement, GST invoice and investment statement validators; saved templates; Audit Ledger compare (matched, only in one, only in the other, amount differs); page-capped trial, packs, annual plan. Export formats xlsx, csv, md. Out of scope: Tally posting, Recon AI, ecommerce converters. Document types PDF, JPG/PNG, docx, xlsx/csv, md/txt preview; anything else is download-only. PDFs and images are view-only; the user edits the extracted data, not the original. Revisions are labelled "edited by you"; revision 1 is never overwritten.

## Brand Commitments

Name: LipiParse ("Lipi" = script or writing; "parse"). Domain and trademark not yet checked. Drive folder `LipiParse/`. Must read well for Gujarati and Hindi users (Devanagari and Gujarati script must render in the interface).

## Evidence on Hand

No customers, testimonials, ratings or usage numbers exist. Do not fabricate any. No logo. Competitor facts are in `docs/ledgerconnect-competitor-analysis.md` (self-reported, dated 2026-12-19). Sample PDFs from accountants not yet collected; demo data in design must be plausible and clearly sample.

## Product Principles

1. Show the original next to the data; never ask for trust without evidence on screen.
2. Failures are visible and specific (which row, which check), never a vague error.
3. The user's edits are theirs: revisions, undo to the original, nothing overwritten.
4. Say plainly where files live and for how long.
5. Work for a CA at month end (dense, fast) and for a first-time individual (clear next step).

## Accessibility & Inclusion

Indic scripts (Devanagari, Gujarati) must render correctly. Keyboard-operable grid and upload. Colour never the only signal for a failed check. Low-end laptops and phone use are likely.
