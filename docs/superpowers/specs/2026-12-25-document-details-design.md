# Customer details and images in Excel: design

Status: draft, awaiting approval. Built after `2026-12-25-encrypted-database-design.md`, so the new data is never
stored unencrypted.

## Intent

"We want all details in Excel so users don't type them manually." Today only the transaction table comes out. The
customer's name and address, account number, IFSC, balances, notes and the bank's images are thrown away.

## Goals

- Every line of text outside the transaction table is kept.
- Where the page shows a label and a value, they are in two cells.
- Images in the document are kept.
- The Excel file reads like the PDF: images and details first, then the transactions, then any text that followed
  them.
- Transactions come out exactly as they do today.

## Non-goals

- Fixed fields per bank, or an AI model that fills fields.
- Looking like the PDF (fonts, colours, exact positions).
- Editing details on screen.
- Searching details.
- Details or images in CSV and Markdown: those stay table only, so they still import cleanly.
- Logos drawn as shapes, not stored as pictures.
- Pictures from photo uploads (JPG, PNG, TIFF) or scanned pages: there the whole page is one picture, so only the
  text is captured.

## Constraints

- 1 GB VM. Modules stay separate services behind their contracts; contract additions are optional fields, so an older
  module or result still works.
- Everything is stored in the encrypted database and deleted with the document.
- Text is written to Excel as text, through the same formula guard as table cells.

## Approaches

| Approach | Trade-off |
|---|---|
| **Capture everything outside the table (chosen)** | Works on any bank and nothing is lost. Labels are as each bank prints them, and unusual layouts may mis-pair. |
| Fixed fields per bank | Consistent columns, but needs setup per bank and drops unlisted fields. Can be added later. |
| AI model fills fields | Handles any layout, but can invent values, and sends data outside or needs a bigger server. |

## What the user sees

```
[bank image]

Account Name        Mr. A B Example
Address             12 Some Road
Account Number      00000000000
IFSC Code           ABCD0000000

Txn Date     Value Date   Description          Debit    Credit    Balance
1 Apr 2026   ...

This is a computer generated statement.
```

One sheet, in that order. The result screen shows the same details above the table, read only; a wrong value is
corrected in Excel.

## Design

### Reading (`ocr_liteparse`)

Also returns the pictures embedded in the document. A picture that covers most of a page is the scan itself and is
left out. Identical pictures are returned once. At most 20 pictures and 5 MB in total; beyond that they are skipped
with a note in the result's checks.

### Splitting (`doc_table`)

The table is found as today. Every line it does not use becomes a detail: `{label, value, place}`, where `place` is
before or after the table.

- A line printed on several pages is kept once, also when only its numbers differ ("Page 1 of 7"). Repeated table
  headers are not details.
- `place` is "before" for lines above the first table header and "after" for everything else.
- A label and value are split into two cells. The colon between them may be part of either, or a block of its own; it
  is dropped. One printed line may hold two or more pairs.
- A value may sit slightly higher or lower than its label (a few points on SBI), so pairing allows more slack than
  the table's line grouping.
- A line with no label that continues the value above it (a second address line) is added to that value, even if it
  contains a colon.
- Any other line is kept whole as `label` with an empty `value`.
- Values are exactly as read; nothing is converted.

A file with no table still gives its details.

### Storing (core)

- `details` is part of each saved version of the result. The edit route copies them into the new version; the edit
  request itself does not change.
- Images are saved once per document, in their own table.
- Pictures are not sent on to `doc_table`.

### Export (`export_xlsx`)

- Excel: images at the top in page order, then the "before" details, the table, then the "after" details. The header
  row of the table stays bold.
- With images or details above the table, no rows are frozen, because the header can sit far down. Without any, the
  sheet is laid out exactly as today. The trial note stays in row 1.
- The Google Drive upload uses the same rendering, so it includes details and images too.
- Trial limits apply to table rows only; details and images are exported in full.
- Adds Pillow, which `openpyxl` needs to place pictures.

### Frontend

The result screen shows the details above the grid. Images are not shown separately: the original is already on the
left.

## Risks

- A label and its value can be split or paired wrongly on unusual layouts.
- Where the table itself is read wrongly today (Barclays and Bank of America samples), the leftover lines will look
  messy in the details.
- A second table in a document becomes plain detail lines.

## How we know it works

- On the SBI sample: account name, address, account number, CIF number, IFSC, MICR, branch and balances each appear
  as a label with its value, and the 123 transactions are unchanged.
- On the 12 sample statements, the transaction rows are identical to before, and every line the table reader sees
  (rotated margin text excluded) appears either in the table or in the details. The samples are third-party or
  personal files kept outside the repository, so this is a local check; committed tests use made-up data.
- The bank image appears once in the Excel file, which opens in Excel without a repair warning.
- A detail beginning with `=` is shown as text, not run as a formula.

## Left to the builder

Names of functions and tables, column widths, spacing, how pictures travel between services, and size of pictures in
the sheet.
