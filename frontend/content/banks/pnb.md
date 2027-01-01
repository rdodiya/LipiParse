---
title: PNB bank statement to Excel
description: Convert a Punjab National Bank (PNB) PDF statement into reviewed Excel, CSV or Markdown, with the original beside the extracted rows.
cta: Upload a file
ctaHref: /workspace/
status: First release
---

## What the statement looks like

PNB digital PDF statements typically print branch and customer details above a 6-column transaction table, followed by general account notes below:

- **Columns:** `Date`, `Instrument ID`, `Amount`, `Type`, `Balance`, `Remarks`.
- **Debit/Credit indicator:** Instead of separate debit and credit columns, transactions use a single `Amount` column paired with a `Type` (`DR`/`CR`) column.

## What LipiParse extracts from it

Tested on an original digital PNB statement:

- **Columns and rows:** All 6 columns (`Date`, `Instrument ID`, `Amount`, `Type`, `Balance`, `Remarks`) are preserved across pages.
- **Details:** Branch header blocks above the table and customer notice lines below the table are captured separately as editable document details.
- **Review and export:** Compare the extracted grid with the original side by side and export to Excel (`.xlsx`), CSV or Markdown.

## Honest limits for this bank

- Where `Instrument ID` is blank in the source statement, that column remains empty in the exported table.
- Monetary columns (`Amount`, `Balance`) are exported as numeric cells in Excel (`#,##0.00`) so totals can be summed directly; `Instrument ID`, dates and details stay text.
- The `Amount` + `Type` (`DR`/`CR`) + `Balance` layout is supported by the server-side running-balance check; always review extracted rows and balances against the original before exporting.
