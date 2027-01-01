---
title: SBI bank statement to Excel
description: Convert an SBI PDF statement into reviewed Excel, CSV or Markdown, and edit any cell beside the original page.
cta: Upload a file
ctaHref: /workspace/
status: First release
---

## What the statement looks like

SBI digital PDF statements often include a Relationship Summary block at the top and one or more account sections (such as Savings and Loan accounts) with a 6-column transaction table:

- **Columns:** `Date`, `Transaction Reference`, `Ref.No./Chq.No.`, `Credit`, `Debit`, `Balance`.
- **Multi-section layout:** Statements that combine multiple account types repeat summary blocks and opening-balance lines between sections.

## What LipiParse extracts from it

Tested on an original multi-page digital SBI statement:

- **Rows and details:** Transaction rows across pages are extracted alongside the Relationship Summary and closing-balance details above and below the table.
- **Review and export:** The side-by-side editor lets you clean up any extra tokens or merged lines before exporting to Excel (`.xlsx`), CSV or Markdown.

## Honest limits for this bank

- **Multi-section statements:** When an SBI statement includes both Savings and Loan sections, opening-balance lines or an extra unnamed column between `Credit` and `Debit` can appear in the extracted table, and metadata lines (such as MICR code) may land as a row.
- **Source `null` tokens:** Where the SBI document prints `null` or `0` placeholders, they appear verbatim in the extracted cells until edited.
- Monetary columns (`Credit`, `Debit`, `Balance`) are exported as numeric cells in Excel (`#,##0.00`) so totals can be summed directly, and supported layouts run a server-side running-balance check. Review and edit cells against the original in the workspace before exporting.
