---
title: Bank of Baroda statement to Excel
description: Convert a Bank of Baroda (BoB) PDF statement into reviewed Excel, CSV or Markdown, with the original page beside every row.
cta: Upload a file
ctaHref: /workspace/
status: First release
---

## What the statement looks like

Bank of Baroda digital e-Statements typically print the bank header, customer address and account details above a 6-column transaction table, followed by nominee and footer notes below:

- **Columns:** `DATE`, `NARRATION`, `CHQ.NO.`, `WITHDRAWAL (DR)`, `DEPOSIT (CR)`, `BALANCE`.
- **Balance column:** Balances are printed with a `Cr` or `Dr` suffix, alongside `Opening Balance` and `Closing Balance` rows.

## What LipiParse extracts from it

Tested on an original multi-page digital Bank of Baroda statement:

- **Columns and rows:** All 6 columns, wrapped transaction narrations, withdrawal/deposit amounts and balance values are extracted cleanly.
- **Details:** Customer header blocks above the table and statutory/nominee notes below the table are separated into editable document details.
- **Review and export:** Compare the extracted grid with the original side by side and export to Excel (`.xlsx`), CSV or Markdown.

## Honest limits for this bank

- Monetary columns (`WITHDRAWAL (DR)`, `DEPOSIT (CR)`, `BALANCE`) are exported as numeric cells in Excel (`#,##0.00`) so totals can be summed directly (`Dr` values are signed negative), while CSV and Markdown preserve the printed `Cr`/`Dr` suffix.
- Supported layouts run a server-side running-balance check; always review extracted rows and balances against the original before exporting.
