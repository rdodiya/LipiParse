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
Pictures are asked for only when the pictures the PDF draws add up to at most `OCR_MAX_IMAGE_PIXELS` (counted from their headers); a PDF of many large scans returns none, and its text is read as usual.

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
| `OCR_MAX_IMAGE_PIXELS` | `40000000` | Most pixels of all the pictures a PDF draws, counted from their headers. Over it the pictures are not extracted and the text is read as usual (the response has no `images`) |
| `OCR_MAX_TEXT_ITEMS` | `20000` | Most native text runs in one document, counted page by page before the word-box, font-code and picture passes (`too_much_text`). The `doc_table` module refuses 20,000 blocks too |
| `OCR_MAX_TEXT_CHARS` | `1000000` | Most characters of native text in one document (`too_much_text`) |

Fixed limits (constants in `service.py`): 50 pages, 150 dpi OCR rendering (OCRia-nano: 250), one OCR worker. Not bounded: a picture drawn
inline in a page's content is not counted by `OCR_MAX_IMAGE_PIXELS`, and the pixels of a scanned page's embedded picture are decoded by the
renderer whatever their number (a 35 megapixel colour scan inside a PDF peaked near 170 MB).

## Errors (all `retryable: false`)

| Code | Status | When |
|---|---|---|
| `empty_file` | 400 | no bytes |
| `corrupt_file` | 400 | not a PDF or image, or a PDF that cannot be read |
| `unsupported_type` | 415 | a recognised but unsupported format (zip/Office, GIF, BMP, WebP, RTF) |
| `file_too_large` | 413 | over `OCR_MAX_FILE_MB` (checked from `Content-Length` before the body is read) |
| `page_too_large` | 422 | an image over `OCR_MAX_PAGE_PIXELS`, or a PDF page too large to be read at 70 dpi or more within it |
| `too_much_text` | 422 | more than `OCR_MAX_TEXT_ITEMS` runs or `OCR_MAX_TEXT_CHARS` characters of text |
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
