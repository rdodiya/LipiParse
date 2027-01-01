# Invoice to Excel: analysis

Date: 25 December 2026. Status: **analysis only, to be built later.**

## What was tested

Six made-up invoices run through the current pipeline (OCR, table reader, Excel export): simple one-page, side-by-side seller and buyer, wrapped descriptions, three pages with totals on the last page, a totals block with tax lines, and a scanned PNG. No real invoices were tested.

## What already works

- Line items and amounts were correct on all six, including 40 rows over three pages (repeated headers and page numbers are dropped).
- Wrapped descriptions join into the right row.
- Totals blocks (subtotal, discount, tax, total, amount due) stay under the table.
- Header text shows as details above the table, in the editor and in Excel. Pictures such as a logo go into Excel.
- Search, find and replace, editing, revisions and export work as for any table.

The scanned image had a few misread words ("Item" read as "wom", "Price" as "Pree Price", one "S" read as "5").

## Problems found

| Problem | Effect | State |
|---|---|---|
| Two lines with the same amount merge (equal tax lines, or subtotal and balance due) | One line is lost | Fixed (`ccd0971`). Still merges if a total's label sits in a text column, not an amount column, and its amount repeats the line above |
| Footer note read as a table row | Extra row to delete | Open |
| Side-by-side seller and buyer paired line by line | Values are kept, but not tagged seller or buyer | Open |
| Invoice number, date, seller, buyer are not named fields | Only free label/value text | Open |
| Amounts are written to Excel as text | Totals cannot be summed in Excel (bank statements too) | Fixed on `feat/bank-ready-exports` (`export_xlsx` writes monetary columns as numeric cells `#,##0.00`) |
| The only checks are empty table, uneven row, blank row | Wrong totals are not flagged | Open |
| No document-type choice at upload | Every file runs the same table pipeline | Open |
| Public site says invoices are "Planned" (`frontend/content/invoices.md`, landing card) | Out of date for what works today | Open |

## Two ways to build it

### 1. Improve what is there (recommended)

Fix the footer row, keep seller and buyer as separate blocks, write amounts as real numbers, and update the invoice page. Same upload, editor and Excel layout. No new concepts.

### 2. Add named fields

Everything in option 1, plus:
- a `document.invoice` module and a document-type choice at upload;
- named fields: invoice number, date, seller, buyer, tax ID, subtotal, tax, total;
- a "Summary" sheet in Excel;
- checks such as lines plus tax equal total.

Much more work, and it needs testing on real invoices.

## Open question (decides which option)

Do users check or edit **one invoice at a time** (option 1), or collect **many invoices into one list** for accounts (option 2)?

## Before building

- Collect real, redacted sample invoices. Made-up ones are not enough to judge accuracy.
- Keep the public copy international: no country-specific tax wording, and no totals-check claim unless one is built.
- Write the design and plan, and approve them.
