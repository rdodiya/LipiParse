# LipiParse

LipiParse turns PDFs, scans and Word documents into checked Excel, CSV or Markdown. The user uploads a file, previews it beside the extracted data, edits and searches it, then exports. Built-in checks (running balance and similar) show per row, and the original stays next to the data. It is meant for CA firms, bookkeepers and individuals handling documents in India, many of them Gujarati or Hindi, scanned or photographed. Tally posting and reconciliation are out of scope. See `PRODUCT.md`.

## Repository layout

| Path | What |
|---|---|
| `frontend/` | Next.js static export (React, TypeScript, Tailwind), served from GitHub Pages. Has a mock core for local work |
| `backend/` | FastAPI core and HTTP modules |
| `backend/core/` | The core: identity, files, jobs, pipeline, SQLite, worker, retention, Google Drive |
| `backend/modules/<name>/` | One replaceable module per folder, all with the same structure |
| `backend/contracts/` | OpenAPI files per module kind, the contract suite, stubs |
| `backend/ci/` | `check_layering.py` |
| `backend/tests/` | Tests of the backend itself |
| `deploy/` | Installer, systemd units, Caddyfile, `RUNBOOK.md` for the VM |
| `clients/` | Placeholder client bundles (real ones stay outside the repository) |
| `docs/` | PRD, plans, design-system notes, competitor analysis |
| `prototype/` | Static HTML prototype of the look |
| `PRODUCT.md`, `DESIGN.md` | Product context and design system |

## Architecture

- The frontend is a static site on GitHub Pages. It has no server of its own and talks only to the core API over HTTPS with `Authorization: Bearer <token>` (no cookies). It reads `config.json` and the core's `GET /public-config` at runtime.
- The core is a FastAPI process that owns identity, files, jobs and the SQLite database. It never imports `modules/`; it calls modules over HTTP through a registry file (`modules.yaml`), using the versioned contract `ca-extract/1`. A module can be swapped for one in any language that passes the contract suite.

| Module | Kind | Port | Purpose |
|---|---|---|---|
| `ocr_liteparse` | ocr | 8101 | PDF text layer and Tesseract OCR; English, Hindi, Gujarati |
| `doc_table` | document | 8102 | Rebuilds rows and columns from OCR boxes, with table and running-balance checks |
| `export_xlsx` | export | 8103 | xlsx (numeric monetary columns), csv and md output |
| `policy_demo` | policy | 8104 | Free demo limits |
| `compare_ledger` | compare | 8105 | Audit Ledger compare of two ledgers |
| `policy_plans` | policy | 8107 | Trial page cap, page packs, annual plan, from a plans YAML |

`modules/_template` (port 8190) is a working example of the module layout. Details: `backend/README.md`, `backend/core/README.md`.

## Run it locally

Frontend with the mock core (no backend needed), from `frontend/`:

```
npm ci
npm run mock        # terminal 1: mock core on http://localhost:8000
npm run dev         # terminal 2: site on http://localhost:3000
```

Open http://localhost:3000/login/ and choose "Continue as dev user". Mock conventions (locked and failing files, `--screens`, `--drive`) are in `frontend/README.md`, "Run it against the mock core".

The real stack (core, worker, three modules, optional compare and policy): see "Run the whole stack locally" in `backend/core/README.md`. Python 3.12; setup is in `backend/README.md`.

## Tests

Frontend, from `frontend/`:

```
npm test            # Vitest, unit and component tests
npm run e2e         # Playwright against the built out/ and the mock core
```

`npm run e2e` needs a build with the Pages base path first and a one-time `npx playwright install chromium`; see `frontend/README.md`, "End-to-end tests".

Backend, from `backend/` with the virtual environment's Python (on Windows `.venv/Scripts/python`):

```
python ci/check_layering.py     # exit 1 if core imports modules
python -m pytest contracts/tests -q
python -m pytest -q             # everything; takes several minutes
```

## Deploy

- **Frontend:** GitHub Pages. In the repository, Settings, Pages, set Source to GitHub Actions once. Set the repository variable `NEXT_PUBLIC_API_ORIGIN` to the origin of the core API and point `frontend/public/config.json` `apiBase` at the same API; `npm run check:out` fails when they disagree. `.github/workflows/pages.yml` runs unit tests, build, `check:out` and deploy on pushes to `main` that touch `frontend/`; Playwright runs beside it and does not block the deploy. Both workflows check out with plain `git clone` because this is a SHA-256 repository, which `actions/checkout` cannot fetch.
- **API:** one VM, per-client config bundles, systemd and Caddy. Follow `deploy/RUNBOOK.md`; the bundle format is in `clients/example-client/README.md`.
- `.github/workflows/backend.yml` runs the layering check, the contract suite and the full backend suite on pushes touching `backend/`.

## Status and known limits

- Real Google sign-in and Google Drive OAuth have not been exercised end to end. Backend tests use fake clients; the frontend flow is tested against the mock core.
- The deployment steps and the VM benchmark have not been run; only the local checks in `deploy/RUNBOOK.md` ("What has NOT been verified") exist.
- OCRia-nano is not pulled and Tesseract is the default OCR, pending a decision on the model licence.
- The free trial has a page cap only; there is no time cap.
- Word (.docx) is read natively by the OCR module (python-docx, no OCR): text and tables become the same positioned blocks as a PDF, so the table reader finds the transaction table. Its page count is an estimate (a Word file has no pages until printed; see `backend/modules/ocr_liteparse/README.md`), enforced by the worker, not at upload. Text inside pictures in a Word file is not read. Old `.doc`, macro-enabled `.docm` and password-protected Word files are refused with `415 unsupported_type`; the original is download-only (no Word preview).
- The demo export's row cap (`DEMO_EXPORT_MAX_ROWS`, default 100 for the January 2027 alpha) is a placeholder; the PRD says "limited to the first rows" without a number.
- The table reader's row and column thresholds are fixed heuristics, not tuned on real scans.
- No payments. Packs and the annual plan are granted by an operator; the plans screen has no buy button, and no prices are set in this repository.
- Templates and Compare ledgers are enabled by default in `DEFAULT_PUBLIC_CONFIG` and the example clients; Plans is off unless `public-config.screens` lists it.

## Docs

- Product requirements: `docs/ca-doc-extractor-prd-v0.5 (1).md`
- Plans: `docs/superpowers/plans/2026-12-19-lipiparse-backend.md`, `docs/superpowers/plans/2026-12-19-lipiparse-frontend.md`
- Design: `DESIGN.md`, `docs/frontend-design-system-options.md`
- Product context: `PRODUCT.md`; competitor notes: `docs/ledgerconnect-competitor-analysis.md`
- Per-area READMEs: `frontend/README.md`, `backend/README.md`, `backend/core/README.md`, `backend/modules/<name>/README.md`
