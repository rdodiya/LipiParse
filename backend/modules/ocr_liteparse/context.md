# ocr_liteparse: engine ruling and first benchmark

## Engine ruling (2026-12-19)

- **LiteParse** (PRD section 7: "LiteParse with OCRia-nano-1.5") is on pypi.org as `liteparse` 2.26.0, licence
  Apache-2.0, abi3 wheels for win_amd64, win_arm64, manylinux_2_28 x86_64/aarch64, musllinux and macOS, no Python
  dependencies. It bundles PDFium (text layer) and Tesseract (via tesseract-rs). It meets rule (1) of the brief, so it is
  the engine. No pypdf/pdfplumber/pymupdf is used.
- **OCRia-nano-1.5** is not a separate PyPI package (`ocria-nano` returns 404); it is LiteParse's optional model
  package, fetched with `liteparse.models.pull("ocria-nano")` (about 60 MB of ONNX models plus ONNX Runtime) under a
  separate model licence (PRD 9). **It was not pulled or benchmarked here**: pulling it means accepting that licence,
  which is the owner's decision, not the build's. The adapter supports it (`OCR_BACKEND=ocria-nano`, 250 dpi).
- **Actually used in every number below: LiteParse 2.26.0 with its bundled Tesseract** (`eng+hin+guj` traineddata,
  150 dpi, 1 OCR worker). This is also the PRD 9 fallback, so the module is usable even if LlamaIndex refuses.
- Tesseract traineddata is not in the wheel: on first use it is downloaded to `%APPDATA%/tesseract-rs/tessdata`
  (Linux: the platform data dir) or to `OCR_TESSDATA`. eng 15.4 MB, hin 11.9 MB, guj 8.5 MB. It is loaded even for pages
  with a text layer, so the VM must either have network on first start or a pre-seeded `OCR_TESSDATA` (B11).

## Benchmark (local, PRD step 0; repeat on the 1 GB VM in B11)

Machine: Windows 11 Enterprise (10.0.26300) laptop, x64, Python 3.12, LiteParse 2.26.0, `OCR_BACKEND=tesseract`.
Command: `python -m modules.ocr_liteparse.bench <samples>` (no `lang`, so `eng+hin+guj`). Tessdata already cached.

Samples (20 pages, invented bank-statement tables, 18 rows per page, generated locally and not committed): text-layer
PDFs printed from HTML by Edge headless with the Windows font Nirmala UI (English 4 pages, Hindi 2, Gujarati 2);
"scans" = those pages rendered to PNG at 150 dpi (English 4, Hindi 2, Gujarati 2) plus a 4-page image-only PDF of the
English PNGs.

| Input | Pages | Seconds per page |
|---|---|---|
| Text-layer PDF (en, hi, gu) | 8 | 0.01 |
| PNG scan, English | 4 | 1.26 to 1.35 |
| PNG scan, Hindi | 2 | 1.09 to 1.11 |
| PNG scan, Gujarati | 2 | 0.69 to 0.76 |
| Image-only PDF, English | 4 | 0.82 |
| **All 20 pages** | 20 | **0.61** (12.2 s total) |

Peak process memory (peak working set, includes native PDFium/Tesseract): 32 MB after import, **166 MB** peak over the
run (139 MB after the first OCRed file).

Reading quality on the synthetic scans (character similarity of the OCR text against the same page's text layer,
`difflib.SequenceMatcher`, page 1):

| Page | Hint `eng+hin+guj` | Hint the page's language only | `en` + that language |
|---|---|---|---|
| English | 0.97 | 1.00 | 1.00 |
| Hindi | 1.00 | 0.12 (dates dropped with `hin` primary) | 1.00 |
| Gujarati | 1.00 | 1.00 | 1.00 |

Hence `?lang=` always adds English as the primary language.

## Screenshots and stray Gujarati/Devanagari in Latin text (2026-12-25)

An uploaded screenshot of an English statement came back with the Gujarati digit 2 (U+0AE8) in place of "R" in 9
amounts and balances, one Devanagari 2, plus dropped R's and minus signs. Two causes, both measured with the module:

- **Scale.** An image's page is its pixels at its own dpi (Windows screenshots say 144, none means 150), so 150 dpi read
  it at its own size: body text about 9 px tall. Test images below, token hits summed over the set, by render dpi:
  150: 400, 200: 451, **250: 463**, 300: 460 (300 lost Gujarati at the larger size). Images now use 250 dpi
  (`IMAGE_DPI`, long side at most `MAX_RENDER_PX`, never under 150); PDFs stay at 150.
- **Languages.** With no hint the module reads `eng+hin+guj`; on small Latin text Tesseract takes some words from guj/hin
  (R as the Gujarati digit 2, "R5" as Gujarati letters). It still did at 300 dpi; `eng` alone never did. Share of
  Devanagari/Gujarati among an OCRed page's letters after the `eng+hin+guj` read: misread Latin pages 0.002 to 0.023,
  Gujarati/Hindi pages 0.92 to 1.00, mixed Gujarati/Hindi + English pages 0.22 to 0.25. A page under `STRAY_SHARE` (0.1)
  is read again in English only. An English page with one Gujarati name had share 0: Tesseract read the name as Latin
  with or without the change.

Test images (generated locally with PIL and Windows Nirmala UI / Arial, not committed): invented statement tables in
English, Gujarati, Hindi, mixed, and English with one Gujarati name, at 13 and 26 px, plus a screenshot-like render of
a sample PDF. Before/after through `service.extract`: truth tokens found 517 -> 578, Gujarati/Hindi tokens found
68 -> 78, wrong-script tokens 24 -> 11. Sample PDFs (12): only one page changed (a scanned Latin page with one stray
character): its transaction ids, all misread before, were read right in 9 of 22.

## Gaps, not measured

- OCRia-nano-1.5: not pulled (licence, above). No time, memory or accuracy numbers for it.
- Real scans: the "scans" are clean renders of digital pages, so the quality numbers are optimistic; real photocopies,
  skew and stamps were not available. Measure on the shared sample PDFs before trusting the accuracy.
- The 1 GB Linux VM: these are laptop numbers. Repeat in B11 with the same command.
- Committed tests use only a Latin text-layer PDF: no OFL font (Noto Devanagari/Gujarati) is on this machine, and the
  Windows Nirmala UI font may not be committed or used in CI. The Hindi/Gujarati runs above are local only.

## VM benchmark (B11): TODO, not run yet

Fill from `deploy/RUNBOOK.md` step 9 on the 1 GB Oracle VM (same samples, same command). No VM number below has been measured.

| Measure | Laptop (above) | VM |
|---|---|---|
| Seconds per page, all 20 pages | 0.61 | TODO |
| Seconds per page, PNG scan en / hi / gu | 1.26 to 1.35 / 1.09 to 1.11 / 0.69 to 0.76 | TODO |
| Pages per hour, one OCR worker (3600 / s per page) | derive from 0.61 | TODO |
| OCR peak RSS (bench) / `MemoryPeak` under the unit | 166 MB (bench) | TODO |
| Idle RSS: ocr / core / worker / doc_table / export / policy | not measured | TODO |
| Idle RSS: Caddy; `free -m` used and swap used, all running | not measured | TODO |
| OCR module stayed under `MemoryMax=320M`? | n/a | TODO |
| Everything fit in 1 GB (else merge modules, RUNBOOK step 12)? | n/a | TODO |

Provisional `MemoryMax` (deploy/): ocr 320M, core 128M, worker 128M, export 128M, doc_table 96M, policy 64M.
Tesseract traineddata SHA-256 (the laptop files used for the numbers above): RUNBOOK step 6.
