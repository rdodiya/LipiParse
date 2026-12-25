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
All embedded pictures are held in memory before filtering (a PDF of many large scans can use noticeably more than text only).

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

Limits (constants in `service.py`): 20 MB per file, 50 pages, 150 dpi OCR rendering (OCRia-nano: 250), one OCR worker.

## Errors (all `retryable: false`)

| Code | Status | When |
|---|---|---|
| `empty_file` | 400 | no bytes |
| `corrupt_file` | 400 | not a PDF or image, or a PDF that cannot be read |
| `unsupported_type` | 415 | a recognised but unsupported format (zip/Office, GIF, BMP, WebP, RTF) |
| `file_too_large` | 413 | over 20 MB (checked from `Content-Length` before the body is read) |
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
