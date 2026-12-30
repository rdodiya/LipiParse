# ocr_liteparse

Kind `ocr` (`contracts/ocr.yaml`). `POST /extract` takes the raw file bytes (optional `?lang=en|hi|gu`, combine with `+`)
and returns pages with text blocks and their boxes (`[x0, y0, x1, y1]` in PDF points, origin top left). A text run whose
words are more than half its height apart is split there into separate blocks (PDFium joins neighbouring table cells such as
`Amount (Rs.)   Balance (Rs.)` into one run); each block's text is the run's text verbatim. LiteParse's ligature repair can rewrite a real character
(`qr9ym` read as `qrtiym`), so a second native-text pass reads the font codes and restores such words.

The response also carries the pictures embedded in the PDF (`images`: `{page, bbox, format, data}` with base64 `data`; bbox as
for blocks), read in that same second pass. A picture is left out when it covers over half its page (a scan or a background),
repeats an earlier one (a logo on every page comes back once), or LiteParse skips it as tiny (under about 25 pt a side). At most
20 pictures and 5 MB of raw bytes are returned, in reading order; the rest are counted in `images_skipped`. `images` and
`images_skipped` are omitted when empty or 0. Formats are whatever the PDF holds (`png`, `jpg` seen). A failure reading
pictures never fails the text: the pass is retried without them, and the text output is exactly what it was without pictures.
Pictures are asked for only when the pictures the PDF draws add up to at most `OCR_MAX_IMAGE_PIXELS` (counted from their dictionaries); a PDF of many large scans returns none, and its text is read as usual.

## Word (.docx)

A Word 2007+ file is read natively in `word.py`: no OCR and no engine (its text is real). Body paragraphs and table cells become
text blocks on estimated A4 pages (a table cell is one block at its column, a paragraph one block per line and per tab-separated
piece), so `doc_table` finds the transaction table exactly as in a PDF; paragraphs before and after it become document details.
Text is verbatim (Gujarati and Hindi stay intact). Pictures embedded in paragraphs come back as `images`, under the same
filter and caps as a PDF's (over half a page, repeats, 20 pictures, 5 MB); **text inside a picture is not read** (no OCR for Word
in this version), and neither are headers, footers, text boxes, content controls, nested tables, comments and tracked-change
history. Page count: a .docx has no pages until it is printed, so `word.py` lays the blocks out (16 pt lines, about 90 characters
per line, 50 pt margins, a page break starts a page) and the pages of that layout are the file's page count, the one place
it is estimated (constants at the top of `word.py`). The core's `max_pages` and the 50-page limit apply to it; real text can only
raise the count, never lower it.

The file is untrusted: it is a zip read from memory (nothing is extracted or written, an entry's name is never a path). Checked
before parsing: at most 500 entries, `OCR_MAX_DOCX_MB` (64) declared bytes in all and `OCR_MAX_DOCX_XML_MB` (8) per XML part (a
bomb is `too_much_text`); content must be Word (`[Content_Types].xml` and `word/document.xml`, a plain document type), a
macro-enabled file (`.docm`, a `vbaProject`) is `unsupported_type` and macros never run; old `.doc` and password-protected Word files
(OLE containers) are `unsupported_type`; a broken zip or document is `corrupt_file` (422). python-docx parses with entities off
and no link or linked picture is fetched. `OCR_MAX_TEXT_ITEMS` and `OCR_MAX_TEXT_CHARS` apply as for PDFs.

## Engine

[LiteParse](https://pypi.org/project/liteparse/) 2.26.0 (Apache-2.0, Rust wheels for Windows and Linux, no system
packages): the PDF text layer comes from PDFium; pages without one (scans, images) are OCRed by its bundled
**Tesseract** (default) or by **OCRia-nano-1.5** with `OCR_BACKEND=ocria-nano` once its model package has been pulled
(`lit models pull ocria-nano`). OCRia-nano is not the default because of its model licence (PRD 9): it needs LlamaIndex's
written answer before customers are charged. The engine sits behind the `Engine` protocol in `service.py`
(`page_count`, `extract` returning `{"pages", "images"}`), so another engine is a new class, not a new module. Benchmark and engine notes: `context.md`.

## Config (environment)

| Variable | Default | Meaning |
|---|---|---|
| `OCR_BACKEND` | `tesseract` | `tesseract` or `ocria-nano` (must be pulled first) |
| `OCR_TESSDATA` | unset | Folder with `eng/hin/guj.traineddata`. Unset: Tesseract downloads them on first use (about 36 MB, needs network), so pre-seed this folder on the VM |
| `OCR_MAX_FILE_MB` | `20` | Largest file, in MB. Keep it above `limits.maxFileMb` of every client that uses this module (the core refuses a larger upload first) |
| `OCR_MAX_PAGE_PIXELS` | `24000000` | Most pixels of one page as it is rendered, and of an image file as it is decoded. A PDF page that would pass it is read at a lower resolution (down to 70 dpi, below that the file is refused); an image over it is refused from its header, before it is decoded (`page_too_large`). Measured with LiteParse 2.26.0: a 24 megapixel PNG peaks near 300 MB, 48 megapixels near 580 MB, a 12 megapixel photo near 190 MB, against `MemoryMax=320M` |
| `OCR_MAX_IMAGE_PIXELS` | `40000000` | Most pixels of all the pictures a PDF draws (picture files and inline pictures), counted from their dictionaries. Over it the pictures are not extracted and the text is read as usual (the response has no `images`) |
| `OCR_MAX_PAGE_PICTURE_MB` | `80` | Most decoded MB, on one page, of the pictures the library holds whole: inline pictures (decoded as soon as the page is opened, even to count the pages), soft and stencil masks, and JBIG2 pictures; an inline picture in a form counts once per drawing of the form (`/Name Do`; a form the content never draws is not counted). Form nesting deeper than 40 levels is not followed or counted, and is never a reason to refuse. Counted from the dictionaries before the library opens the file; over it the file is refused (`page_too_large`). A picture file without a mask is decoded line by line and is not counted (a 900 megapixel one peaked near 100 MB). Measured with LiteParse 2.26.0 on Windows, per page: 80 MB inline RGB near 240 MB, 80 MB inline grey near 220 MB, an 80 MB soft mask near 170 MB, against `MemoryMax=320M`; a 500 dpi A4 scan in RGB is 73 MB |
| `OCR_MAX_TEXT_ITEMS` | `20000` | Most native text runs in one document, counted page by page before the word-box, font-code and picture passes, and most blocks in the response (OCRed words and runs split at column gaps), counted after (`too_much_text`). The `doc_table` module refuses 20,000 blocks too |
| `OCR_MAX_TEXT_CHARS` | `1000000` | Most characters of native text in one document (`too_much_text`) |

Fixed limits (constants in `service.py`): 50 pages, 150 dpi OCR rendering (OCRia-nano: 250), one OCR worker. Not bounded: pictures in
annotation appearances; a file whose structure the counting parser (pypdf) cannot open at all, or reads differently from the library,
is not counted (a page it opens but cannot follow is refused).

## Errors (all `retryable: false`)

| Code | Status | When |
|---|---|---|
| `empty_file` | 400 | no bytes |
| `corrupt_file` | 400 | not a PDF, image or Word file, or a PDF that cannot be read |
| `corrupt_file` | 422 | a Word file whose zip or document cannot be read |
| `unsupported_type` | 415 | a recognised but unsupported format (a zip that is not a .docx, macro-enabled .docm, old .doc or locked Word file, GIF, BMP, WebP, RTF) |
| `file_too_large` | 413 | over `OCR_MAX_FILE_MB` (checked from `Content-Length` before the body is read) |
| `page_too_large` | 422 | an image over `OCR_MAX_PAGE_PIXELS`, a PDF page too large to be read at 70 dpi or more within it, or a page whose whole-decoded pictures pass `OCR_MAX_PAGE_PICTURE_MB` |
| `too_much_text` | 422 | more than `OCR_MAX_TEXT_ITEMS` runs or blocks, or `OCR_MAX_TEXT_CHARS` characters of text; a Word file over the zip limits above |
| `page_limit` | 422 | more than 50 pages (counted before any extraction) |
| `password_required` | 422 | an encrypted PDF reached the module. The core opens locked PDFs at upload and sends the decrypted copy, so this is a fallback for a locked file the core could not read |
| `invalid_request` | 422 | unknown `lang` |

Without `lang` all three languages are read (the core sends no hint). English is always read, first: with Hindi as the
primary Tesseract language the dates of a statement were dropped (`context.md`).

## Run and test (from `backend/`)

```
uvicorn --factory modules.ocr_liteparse.app:create_app --host 127.0.0.1 --port 8101
python -m pytest contracts/tests --base-url http://127.0.0.1:8101 --kind ocr
python -m pytest modules/ocr_liteparse/tests
python -m modules.ocr_liteparse.bench <folder of samples> [--lang gu]
```

Register it in the core's `modules.yaml` as `ocr: http://127.0.0.1:8101` (see `core/README.md`).
