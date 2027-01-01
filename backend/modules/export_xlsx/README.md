# export_xlsx

Kind `export` (`contracts/export.yaml`). Structured rows in, file bytes out: `xlsx` (openpyxl, MIT, and Pillow, both pinned in
`requirements.txt`), `csv` and `md` (stdlib). It never touches the network or the disk, and logs nothing from the document.

| File | Role |
|---|---|
| `app.py` | `create_app()`, routes `/health`, `/manifest`, `/render`, error handlers |
| `service.py` | `render()`: the three writers, the injection guard, the ceilings (pure) |
| `schemas.py` | pydantic models of the request and the manifest |

## `POST /render`

Request: `{"columns": [{field, header}], "rows": [{field: string | number | null}], "format": "xlsx" | "csv" | "md", "options": {"max_rows"?, "watermark"?}, "details"?, "images"?}`.
The response body is the file; `Content-Type` is `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`,
`text/csv; charset=utf-8` or `text/markdown; charset=utf-8`. The core adds `Content-Disposition`.

| | xlsx | csv | md |
|---|---|---|---|
| Header | bold row, frozen (`A2`) | first record | `\| Date \| ... \|` then `\| --- \| ... \|` |
| Cells | Monetary columns (`Amount`, `Debit`, `Credit`, `Withdrawal`, `Deposit`, `Balance`, `Total`, etc.) parse valid numbers (including Indian/Western grouping, currency symbols, `CR`/`DR`, parentheses, leading/trailing minus) into native Excel numeric cells (`#,##0.00`) so `SUM()` works directly. Leading-zero codes (`007`), long IDs, dates, details, non-money strings and guarded formulas stay text (`@`). JSON numbers stay numbers | stdlib `csv`, CRLF record ends, every field quoted (`QUOTE_ALL`; commas, quotes, line breaks inside a cell are safe) | `<` `>` `&` become entities; `\` `\|` `[` `]` `!` and backtick are backslash-escaped (no HTML, links or images from cell text); line breaks become `<br>` |
| Encoding | UTF-8 inside the zip | **UTF-8 with BOM**, so Excel reads Gujarati and Hindi correctly | UTF-8, no BOM |
| Column widths | from the longest line of header or cell, 8 to 60 characters | n/a | n/a |
| `null` | empty cell | empty field | empty cell |

### Options

- `max_rows`: at most this many **data** rows (the header is extra). `0` gives the header alone.
- `watermark`: the text to stamp (the core passes the policy module's value, for example "Trial: first 5 rows").
  - xlsx: a bold-italic note in row 1 of the `Data` sheet; the header moves to row 2 and the freeze pane follows it.
  - csv: CSV has no comments, so the text is a **last record** (first field, the rest empty).
  - md: a blank line, then the text as a closing paragraph (the table stays valid).

### Details and pictures (xlsx only; csv and md ignore them)

Request fields `details: [{label, value, place: "before" | "after"}]` and `images: [{data: <base64>}]` (both optional;
bad base64 is a 422 `invalid_request`). The trial limits (`max_rows`, `watermark`) cut table rows only; details and
pictures are always exported in full. Sheet `Data`, rows from the top:

1. the trial note (if any), always row 1
2. each picture anchored at column A of the next row, scaled down to fit 240 x 80 px keeping its aspect (never enlarged),
   followed by `ceil(height / 20)` empty rows
3. "before" details as `label | value` (`label` alone when the value is empty)
4. the bold header and the table rows (no header row when there are no columns)
5. "after" details

One empty row separates two groups that both have content; an empty group leaves no gap. With no pictures and no "before"
details the sheet is laid out as before (frozen `A2`, or `A3` with the trial note); otherwise nothing is frozen. Detail
text passes the same injection guard and text format as table cells; detail labels count toward the width of column A,
values toward column B.

Pictures use Pillow (HPND, pinned in `requirements.txt`) only to read the header. PNG, JPEG and GIF bytes are embedded as
they are, so nothing is decoded and memory stays flat under the unit's `MemoryMax`. A picture is **skipped** (the workbook
still renders) when Pillow cannot open it or its checksums fail, when it is another format (BMP, TIFF, WebP would need a
decode and re-encode), or when it is over 4,000,000 pixels (2,000 x 2,000). More than 20 pictures or 5 MB of them in
total is refused (`too_many_images`).

### Formula-injection guard (xlsx and csv, headers and cells)

A string cell that a spreadsheet could read as a formula gets a single quote **in front of it**:

- starts with `=`, `+`, `@`, a tab, a carriage return, a line feed or a full-width `＝ ＋ － ＠` (U+FF1D, FF0B, FF0D, FF20), or
- starts with `-` and is **not** a plain negative amount (`-`, an optional `$ € £ ₹ ¥`, digits, commas, optional `.digits`;
  Rand amounts such as `-R2 000.00` need both decimals) or a lone `-` (how some statements print an empty cell).

So `=1+1` becomes `'=1+1`, `-cmd|' /C calc'!A0` becomes `'-cmd|...`, but `-980.50`, `-2,13,530.00`, `-$4,465.35`, `-`, `(980.50)`, `980.50-`,
dates and ordinary text are left alone. The quote is part of the cell text (the escape OWASP prescribes); in xlsx every
string cell is also stored as a string, never as a formula. `md` output is not a spreadsheet and is not guarded.

csv also applies the same guard to every part of a value that follows a `;` or a tab (`a;=1+1` becomes `a;'=1+1`), because
a spreadsheet with `;` as list separator splits the cell there. Xlsx cells are never split, so that extra step is csv only.

xlsx also drops characters XML cannot hold (control characters `\x00` to `\x08`, `\x0b`, `\x0c`, `\x0e` to `\x1f`, and `\ufffe`, `\uffff`).
A carriage return inside an xlsx cell is read back as a line feed (XML normalises it).

## Errors (all `retryable: false`, 422)

| Code | When |
|---|---|
| `invalid_request` | the body does not match the contract (never echoed back) |
| `unsupported_format` | `format` is not `xlsx`, `csv` or `md` |
| `too_many_rows` | more than 50,000 rows after `max_rows` is applied, or more than 50,000 details |
| `too_many_images` | xlsx: more than 20 pictures, or more than 5 MB of them in total |
| `too_many_columns` | more than 100 columns |
| `cell_too_long` | an xlsx cell longer than 32,767 characters (Excel's limit; truncating would lose data) |

No columns is allowed: `md` is empty, `csv` has empty records, `xlsx` an empty sheet.

## Run and test (from `backend/`)

```
uvicorn --factory modules.export_xlsx.app:create_app --host 127.0.0.1 --port 8103
python -m pytest contracts/tests --base-url http://127.0.0.1:8103 --kind export
python -m pytest modules/export_xlsx/tests
```

Register it in the core's `modules.yaml` as `export: http://127.0.0.1:8103` (see `core/README.md`).
