# doc_table

Kind `document` (`contracts/document.yaml`), document type `table`. The generic table module: it turns the `ocr`
module's output (pages of text blocks with boxes) into `columns` and `rows`, and checks them with three generic rules.
Bank-statement and GST modules are later modules on the same contract (running balance and so on); this one knows no
document type's business rules. No extra dependencies beyond FastAPI and pydantic; it never touches the file or the network.

| File | Role |
|---|---|
| `app.py` | `create_app()`, routes `/health`, `/manifest`, `/parse`, `/validate`, error handlers |
| `service.py` | `parse()`: the table reconstruction (pure) |
| `details.py` | `find_details()`: the lines outside the table as label / value pairs (pure) |
| `rules.py` | `validate()`: the validation rules, pure functions `(columns, rows) -> checks` |
| `schemas.py` | pydantic models of the requests and responses |

## `POST /parse`

Request: `{"ocr": <ocr ExtractResult>, "document_type": "table"}`. Only `pages[].page` and `pages[].blocks[].text|bbox`
are used (`bbox` is `[x0, y0, x1, y1]`, origin top left). Response `{columns, rows, details}`:

```json
{
  "columns": [{"field": "date", "header": "Date"}, {"field": "narration", "header": "Narration"}, {"field": "amount", "header": "Amount"}],
  "rows": [{"date": "07/04/2026", "narration": "Salary credit", "amount": "2,13,530.00"}],
  "details": [{"label": "Account Name", "value": "Mr. A B Example", "place": "before"}]
}
```

`details` are the lines the table did not use (customer name and address, account number, notes, a footer), each a `label`,
a `value` (`""` when the line has none) and a `place` (`before` the table's first header line, else `after`; all `before`
when there is no table). The table is found exactly as before; details never change `columns` or `rows`. The rules (see
`details.py`):

- A line printed on several pages is kept once, also when only its numbers differ (`Page 1 of 7`); the same line twice on
  one page is kept twice. Repeated table headers are not details.
- A value may be printed a few points off its label's line: lines whose centres are within 0.8 x the text height and whose
  x ranges do not overlap are read as one (`PAIR_TOL`), while stacked lines (address lines 1 and 2) stay apart.
- A `:` is a separator at the start or end of a cell, or when the character before it (spaces aside) is not a digit and
  whitespace or the cell end follows it (`10:30`, `https://` are not). Separators are dropped; a block that is only `:` is one.
- A piece of text before a separator is a label, the pieces after it up to the next label its value. A line with no separator
  and two cells is one pair; any other line is one label-only detail.
- A line starting at or right of the previous value (less one cell gap), below the label, within 2 x the text height under a
  detail that has a value, continues that value (joined by one space), even if it contains a colon.

How the table is rebuilt (geometry only, so Gujarati, Hindi and English behave the same):

1. **Lines.** Per page, blocks whose vertical centres are within 0.5 x the median text height are one line. Vertical margin
   text (a block taller than wide) is skipped.
2. **Cells.** In a line, blocks closer than 0.5 x the text height are one cell (words become a narration).
3. **Rows and header.** A row is a line with two or more cells, one of them an amount as printed (`2,13,530.00`, `(980.50)`,
   `$310.45`, `R27 333.78`, `300.00 (Dr)`, `118.00 DR`, `£13.53+`). The header is the digit-free line that heads the most rows
   (so an address block or a summary box above the table is not taken for it); a dated row counts even with empty cells, and
   inside a run of rows neither a date line without amounts nor a digit-free wrapped narration line (right under a row, past
   the first column) ends it or heads the rows after it. A digit-free line right above or below the header is part of
   it (two-line headers). Without amount rows, the header is the first line with at least as many cells as the most common
   multi-cell line. Everything above it is dropped. Dropped as well: repeated headers (compared ignoring case and spacing) and
   the page title lines above them, page furniture (a line at the same height on at least 60% of the pages, numbers ignored:
   address blocks, `Page 2 of 15`, an account-number line), pages without a money row once the table has begun, and whatever
   follows another text line after the table's last row (a fee summary, a second table).
4. **Columns.** The table's rows are laid over the x axis; the bands covered by more than 15% of them are the columns. This
   is why right-aligned numbers (different left edges, same right edge) and left-aligned text both work, and why one address
   or summary line crossing a gap does not merge two columns. A header word over no band adds a column (one empty in most
   rows). A cell goes to the band it overlaps most.
5. **Wrapped lines.** A line with a date (first column) starts a row; so does a dateless line with an amount (a second entry on
   the same date) unless it sits within one text height of a row line whose amounts it does not overwrite. Between two row
   lines the boundary is the widest vertical gap, so wrapped narrations join the right row whether the statement aligns cells
   at the top, centre or bottom. Lines after a page's last row join it while each gap stays within 2 x the text height.
6. **Fields.** `field` is the header in snake_case from its Latin letters and digits (`Value Date` -> `value_date`), `column_<n>`
   when it has none (Gujarati, Hindi or blank headers), `_2`, `_3` on repeats. `header` is the text as read.

Text is returned **verbatim**: no normalisation, no script conversion, no number parsing. `2,13,530.00` and `(980.50)` stay
strings; an empty cell is `""`. Every row has every column. Same input, same output. No table found (no page, no text, or no
line with two cells) gives `{"columns": [], "rows": []}`, which `/validate` reports as `empty_table`.

## `POST /validate`

Request: `{"columns": [...], "rows": [...], "document_type": "table"}` (the type is optional). Response `{"checks": [...]}`,
each `{id, ok, message, row?, field?}`. Every rule is reported on every call so the UI can show the passes:

| Rule | Passing entry | Failing entries |
|---|---|---|
| `empty_table` | `empty_table`, "The table has N rows." | `empty_table`, "The table has no rows." |
| `ragged_row` | `ragged_row`, one entry | one per row whose cells are not exactly the columns (a cell missing or one that belongs to no column): id `ragged_row-<row number from 1>`, `row` (0-based), `field` (the first missing cell) |
| `blank_row` | `blank_row`, one entry | one per row where every cell is empty or whitespace: id `blank_row-<n>`, `row`, `field` (the first column) |
| `running_balance` | `running_balance`, one entry (only when columns unambiguously form a bank-statement balance layout) | one per mismatched row (`balance-<n>`, `row`, `field`) plus one failing `running_balance` summary; auto-detects oldest-first vs newest-first and uses exact `Decimal` arithmetic; supports `debit`/`withdrawal` + `credit`/`deposit` + `balance` and `amount` + `type` (`DR`/`CR`) + `balance`; silent on non-bank, ambiguous, or comma-decimal tables |

Failing ids carry the row number because the UI keys its checks list by `id`. `row` is the 0-based index the UI uses. Messages hold
counts and row numbers only, never cell content. `parse` always returns complete rows, so `ragged_row` catches rows edited or
assembled elsewhere; an OCR miss shows up as an empty cell (and as `blank_row` when the whole row is empty).

## Errors (all `retryable: false`)

| Code | Status | When |
|---|---|---|
| `invalid_request` | 422 | the body does not match the contract (missing `ocr`, `columns`, `rows`; a `bbox` that is not 4 numbers). The message never echoes the body |
| `unsupported_document_type` | 422 | `document_type` is not `table` |
| `too_many_blocks` | 422 | more than `DOC_TABLE_MAX_BLOCKS` text blocks (default 20,000, about 50 dense pages), counted in the raw `/parse` body before it is decoded |
| (plain `413`) | 413 | a body over `DOC_TABLE_MAX_BODY_MB`, counted as it arrives, before anything is decoded |
| `table_too_wide` | 422 | the table has more than `DOC_TABLE_MAX_COLUMNS` columns (default 50), checked before any row is built |
| `table_too_large` | 422 | rows x columns is over `DOC_TABLE_MAX_CELLS` (default 200,000, the most a saved edit may hold) |

## Config (environment)

| Variable | Default | Meaning |
|---|---|---|
| `DOC_TABLE_MAX_BODY_MB` | `12` | Largest request body, MB. The largest ordinary `/parse` body (20,000 blocks holding 1,000,000 Gujarati characters) is about 5 MB and a saved edit's `/validate` body at most about 10 MB. Measured on Windows: the worst 12 MB `/parse` body the block count lets through adds about 20 MB to the process (about 55 MB idle), against `MemoryMax=96M` |
| `DOC_TABLE_MAX_BLOCKS` | `20000` | Most text blocks in a request. In `/parse` the objects, arrays and values outside strings are counted before the body is decoded (a decoded one-letter block takes about ten times its bytes); one page also holds at most this many blocks and a request at most 1,000 pages |
| `DOC_TABLE_MAX_COLUMNS` | `50` | Most columns of the table found; ordinary statements have under 15 |
| `DOC_TABLE_MAX_CELLS` | `200000` | Most rows x columns of the table found |

Nothing is logged from the document.

## Known limits (heuristics)

- Columns closer than about 0.5 x text height merge into one (very tight gutters). Text that spans two columns joins the one it overlaps most.
- A table without a header row loses its first row to the header. A header OCR'd differently on a later page is not recognised as repeated and becomes a row.
- In a table whose first column holds dates, an undated line that is a "Total ..." line, a section title (starts in the first column, no amount) or an opening/closing balance line ("Opening balance", "Ending balance", "Balance forward") is a detail, wherever it sits. Other label lines ("TRANSACTION TOTAL", "TOTALS AT END OF PAGE") have amounts, so they stay rows. A dated "Start Balance" / "End balance" line stays a row.
- A repeated header is recognised when its cell count and first and last cell equal the header's ("Date | Transaction description | Amount" over a sub-table); a different table that only shares those words is not told apart.
- A headerless band holding a few non-amount tokens (a "CO" drifting right of a narration) joins the text column on its left; a sparse unnamed column of numbers or codes is kept.
- A line wholly right of the header's end (a margin note, "Services Compensation Scheme") is not a header line.
- An amount line (no date) right under a dated line that has no figures is that line's row; under a dated line with figures it is a second entry.
- Rows are found by the first column: a table whose first column is often empty (a date printed once per day) relies on the amount rule above, and a wrapped line in such a table can only be told apart by the gaps.
- Under a page's last transaction (a line with a date at the start of the first column, or a row with an amount the line above does not repeat: a text layer that prints the running balance on every line does not hold the table open), a line that starts
  in the first column or sits more than 2 x the text height below the line above it is not a row: it and every line after it on
  that page are details (`after`), so a footer stays out of the table. Only wrapped lines starting right of the first column,
  within 2 x the text height of each other, join the last row. Dates are recognised as `01/04/2026`, `2026-04-01`, `1 Apr
  2026`, `Apr 1`; a table whose first column has none of these keeps the older rule (a footer under it can become a row).
- A footer printed in the middle of a page's rows, or a text line with an amount, stays a row.
- A large gap inside one cell's text (for example a reference number, then a name) splits the cell and can add a column. Text beside the table (a sidebar) at the header's height can add a column.
- One table per document (the best header onward); a statement with several accounts or sections with other columns is read with one set of columns. In a dated table the section titles and totals are details, but summary boxes of a second account, a two-up list of checks ("6623 -100.00 08/12/24 6624") and a "continued on the next page" note can still become rows (Bank of America).
- Measured on 121 example statements from financefileconverter.com (local, not in the repository; `ci/run_samples.py`), by the share of rows carrying an amount: 73 read cleanly (at least 95%; was 54), 28 have extra rows (60% to 95%; was 45), 15 read wrong (under 60%; some are letters or card statements, not account tables; was 17). Five more were refused by the reader as `page_too_large` (not this module; a reader bug fixed in `e7f9a57`): they now return tables but are not in these counts and have not been classed. Barclays now has its five columns and a clean tail but keeps three extra rows (Start Balance, End balance and a "Continued" line); Bank of America has its three columns and about nine extra rows of the kind above.
- Heights come from the median block on each page; pages scanned at very different scales in one file are not compared.

## Run and test (from `backend/`)

```
uvicorn --factory modules.doc_table.app:create_app --host 127.0.0.1 --port 8102
python -m pytest contracts/tests --base-url http://127.0.0.1:8102 --kind document
python -m pytest modules/doc_table/tests
```

Register it in the core's `modules.yaml` as `document.table: http://127.0.0.1:8102` with `table: [ocr, document.table, export]`
(see `core/README.md`). The tests use hand-built OCR output (`tests/samples.py`): a Date / Narration / Amount statement, a
5-column debit/credit one, a multi-page one with repeated headers and a Gujarati header over Gujarati, Hindi and English cells.
