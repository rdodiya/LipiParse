---
title: ICICI Bank statement to Excel
description: Convert an ICICI Bank savings or current account PDF statement into reviewed Excel, CSV or Markdown, with the original page beside the extracted rows.
cta: Upload a file
ctaHref: /workspace/
status: First release
---

## What the statement looks like

ICICI Bank digital PDF statements typically print a summary header above the table (branch details, account holder details and statement period) and a 6-column transaction table:

- **Columns:** `DATE`, `MODE`, `PARTICULARS`, `DEPOSITS`, `WITHDRAWALS`, `BALANCE`.
- **Multi-line narrations:** Payment and transfer narrations frequently wrap across multiple lines under `PARTICULARS`.
- **Page footers:** Registered office and statutory text appear after the table.

## What LipiParse extracts from it

Tested on an original multi-page digital ICICI Bank statement:

- **Columns and rows:** All 6 columns are preserved and multi-line `PARTICULARS` narrations are joined into their respective transaction rows across pages.
- **Details:** Header and footer blocks above and below the transaction table are captured separately as editable document details.
- **Review and export:** You can compare every row against the original side by side, fix any cell, and export to Excel (`.xlsx`), CSV or Markdown.

## Honest limits for this bank

- On some ICICI Bank layouts, the `MODE` column is blank in the source table and remains empty in the output.
- Monetary columns (`DEPOSITS`, `WITHDRAWALS`, `BALANCE`) are exported as numeric cells in Excel (`#,##0.00`) so totals can be summed directly; dates and details stay text.
- Supported layouts run a server-side running-balance check; always review extracted rows and balances against the original before exporting.
