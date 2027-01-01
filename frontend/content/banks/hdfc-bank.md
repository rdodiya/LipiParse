---
title: HDFC Bank statement to Excel
description: Convert an HDFC Bank PDF statement into reviewed Excel, CSV or Markdown, with the original page beside every transaction row.
cta: Upload a file
ctaHref: /workspace/
status: First release
---

## What the statement looks like

HDFC Bank digital PDF statements typically print branch, customer and statement summary details above a 7-column transaction table:

- **Columns:** `Date`, `Narration`, `Chq./Ref.No.`, `Value Dt`, `Withdrawal Amt.`, `Deposit Amt.`, `Closing Balance`.
- **Multi-line narrations:** Payment and transfer references frequently wrap across multiple lines under `Narration`.

## What LipiParse extracts from it

Tested on an original multi-page digital HDFC Bank statement:

- **Columns and rows:** All 7 columns are preserved across pages, with wrapped `Narration` lines joined into each transaction row and withdrawal or deposit amounts aligned to their respective columns.
- **Details:** Branch and customer details above the table and footer notes below it are separated into editable document details.
- **Review and export:** Compare every row against the original side by side, edit any cell if needed, and export to Excel (`.xlsx`), CSV or Markdown.

## Honest limits for this bank

- Monetary columns (`Withdrawal Amt.`, `Deposit Amt.`, `Closing Balance`) are exported as numeric cells in Excel (`#,##0.00`) so totals can be summed directly; dates, reference numbers and details stay text.
- Supported layouts run a server-side running-balance check; always review extracted rows and balances against the original before exporting.
