---
title: Bank statements to Excel
description: Upload a bank statement as a PDF, scan, phone photo or Word file. LipiParse reads each transaction into a row, shows it beside the original, and lets you fix any cell before you export.
cta: Upload a file
ctaHref: /workspace/
status: First release
---

## What you give it

- **Input.** Digital PDF, scanned PDF, phone photo (JPG, PNG or TIFF) or Word file (.docx). Locked PDFs ask for the password once and never store it.
- **Word files.** Text and tables are read directly. Pictures inside a Word file are not read. Old .doc, macro-enabled .docm and password-protected Word files are not accepted.
- **Languages.** English, Gujarati and Hindi narrations stay in their own script.

## What you get back

- **Columns.** Date, narration, debit, credit, balance.
- **Review.** The original page sits beside the rows, so you can compare them and fix any cell. Every save is a new revision.
- **Checks.** Supported bank-statement layouts (debit/credit/balance, withdrawal/deposit/balance, or amount/type/balance) run a server-side running-balance check in addition to structural table checks.
- **Output.** Excel (.xlsx), CSV or Markdown, from the latest revision. Monetary columns export as numeric cells in Excel (`#,##0.00`) so totals sum directly; CSV and Markdown stay text-exact.

## Where this stands

Table extraction is in the first release.

Per-bank guides tested on original statements:

- [ICICI Bank statement to Excel](/banks/icici-bank/)
- [SBI bank statement to Excel](/banks/sbi/)
- [Bank of Baroda statement to Excel](/banks/bank-of-baroda/)
- [HDFC Bank statement to Excel](/banks/hdfc-bank/)
- [PNB bank statement to Excel](/banks/pnb/)

For the steps, see [how to convert a bank statement to Excel](/how-to/bank-statement-to-excel/).
