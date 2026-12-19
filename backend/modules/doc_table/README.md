# doc_table

Kind `document` (`contracts/document.yaml`), document type `table`. The generic table module: it turns the `ocr`
module's output (pages of text blocks with boxes) into `columns` and `rows`, and checks them with three generic rules.
Bank-statement and GST modules are later modules on the same contract (running balance and so on); this one knows no
document type's business rules. No extra dependencies beyond FastAPI and pydantic; it never touches the file or the network.

| File | Role |
|---|---|
| `app.py` | `create_app()`, routes `/health`, `/manifest`, `/parse`, `/validate`, error handlers |
| `service.py` | `parse()`: the table reconstruction (pure) |
| `rules.py` | `validate()`: the validation rules, pure functions `(columns, rows) -> checks` |
| `schemas.py` | pydantic models of the requests and responses |

## `POST /parse`

Request: `{"ocr": <ocr ExtractResult>, "document_type": "table"}`. Only `pages[].page` and `pages[].blocks[].text|bbox`
are used (`bbox` is `[x0, y0, x1, y1]`, origin top left). Response `{columns, rows}`:

```json
{
  "columns": [{"field": "date", "header": "Date"}, {"field": "narration", "header": "Narration"}, {"field": "amount", "header": "Amount"}],
  "rows": [{"date": "07/04/2026", "narration": "Salary credit", "amount": "2,13,530.00"}]
}
```

How the table is rebuilt (geometry only, so Gujarati, Hindi and English behave the same):

1. **Lines.** Per page, blocks whose vertical centres are within 0.5 x the median text height are one line.
2. **Cells.** In a line, blocks closer than 0.8 x the text height are one cell (words become a narration).
3. **Header.** The first line with at least as many cells as the most common multi-cell line (so a title line with fewer cells
   is not mistaken for it). Everything above it is dropped. On later pages the lines above a repeated header are dropped
   too, and the repeated header itself (compared ignoring case and spacing). Pages without a repeated header simply continue.
4. **Columns.** Every cell of the table is laid over the x axis; the empty stretches (at least 0.8 x text height) are the column
   boundaries. This is why right-aligned numbers (different left edges, same right edge) and left-aligned text both work. A cell
   goes to the band it overlaps most.
5. **Fields.** `field` is the header in snake_case from its Latin letters and digits (`Value Date` -> `value_date`), `column_<n>`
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

Failing ids carry the row number because the UI keys its checks list by `id`. `row` is the 0-based index the UI uses. Messages hold
counts and row numbers only, never cell content. `parse` always returns complete rows, so `ragged_row` catches rows edited or
assembled elsewhere; an OCR miss shows up as an empty cell (and as `blank_row` when the whole row is empty).

## Errors (all `retryable: false`)

| Code | Status | When |
|---|---|---|
| `invalid_request` | 422 | the body does not match the contract (missing `ocr`, `columns`, `rows`; a `bbox` that is not 4 numbers). The message never echoes the body |
| `unsupported_document_type` | 422 | `document_type` is not `table` |
| `too_many_blocks` | 422 | more than 20,000 text blocks (about 50 dense pages) |

Nothing is logged from the document.

## Known limits (heuristics)

- Columns closer than about 0.8 x text height merge into one (very tight gutters). Text that spans two columns joins the one it overlaps most.
- A table without a header row loses its first row to the header. A header OCR'd differently on a later page is not recognised as repeated and becomes a row.
- A narration that wraps onto a second line becomes its own row (empty date and amount), and page footers such as "Page 1 of 2" can become rows of one cell: neither is merged or dropped. Edit them in the UI.
- A large gap inside one cell's text (for example a reference number, then a name) splits the cell and can add a column.
- One table per document (the first header onward); a second table with other columns is read with the first's columns.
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
