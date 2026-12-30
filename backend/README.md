# LipiParse backend

A multi-tenant FastAPI **core** (identity, files, jobs, pipeline, encrypted SQLite) plus replaceable HTTP **modules**
(ocr, document, export, policy, compare) behind one versioned contract, `ca-extract/1`.
Spec: `docs/ca-doc-extractor-prd-v0.5 (1).md` (section 8). Plan: `docs/superpowers/plans/2026-12-19-lipiparse-backend.md`.

## Layout

```
backend/
  contracts/     OpenAPI files per kind (common, ocr, document, export, policy, compare), the contract suite, stubs
    tests/       pytest suite, takes --base-url and --kind, language-neutral (HTTP only)
    stubs/       one FastAPI stub per kind, plus deliberately broken variants
  core/          the core process (B2 onwards)
  modules/<name>/  one folder per module, all identical in structure (below)
  ci/            check_layering.py
  tests/         tests of the backend itself (layering, contract suite, module layout)
```

## Module structure (the same for every module)

```
modules/<name>/
  __init__.py
  app.py            FastAPI app factory create_app() and routes; thin
  service.py        pure logic, no HTTP; unit-testable alone
  schemas.py        pydantic request and response models
  manifest.yaml     name, kind, version, contract_version, capabilities  (served at GET /manifest)
  requirements.txt  this module's own pinned dependencies
  tests/            the module's tests
  README.md
```

`modules/_template/` is a working example (`/health` and `/manifest`). `tests/test_module_layout.py` fails when a
module folder deviates from this layout.

### Modules

| Module | Kind | Port | Notes |
|---|---|---|---|
| `_template` | (ocr) | 8190 | example layout, `/health` and `/manifest` only |
| `ocr_liteparse` | ocr | 8101 | LiteParse (PDF text layer + bundled Tesseract; OCRia-nano opt-in), en/hi/gu; see its `context.md` |
| `doc_table` | document | 8102 | generic table: rebuilds rows and columns from OCR boxes, checks `empty_table`, `ragged_row`, `blank_row` |
| `export_xlsx` | export | 8103 | xlsx (openpyxl), csv (UTF-8 with BOM) and md; text-exact cells, formula-injection guard, `max_rows` and `watermark` options |
| `policy_demo` | policy | 8104 | free demo: 10 lifetime scans per user, 5 pages per scan, 10 scans per IP per day (`trial_exhausted`, `page_limit`); own SQLite file `POLICY_DEMO_DB` |
| `policy_plans` | policy | 8107 | trial page cap, page packs, annual plan; all numbers from a plans YAML (`POLICY_PLANS_CONFIG`), none in code; reserves pages at `/authorize`, records them at `/usage`; optional `GET /balance`; operator `POST /grant` (token `POLICY_PLANS_ADMIN_TOKEN`); own SQLite file `POLICY_PLANS_DB` |
| `compare_ledger` | compare | 8105 | Audit Ledger compare: two ledgers in, matched / only in one / only in the other / amount differs out, by date and exact `Decimal` amount; reads Indian grouping, brackets, Dr/Cr and Indian date formats; `period_mismatch` warning |

### Add a module

1. `cp -r modules/_template modules/<name>`; replace `modules._template` with `modules.<name>` in the imports.
2. Set `name`, `kind` and `capabilities` in `manifest.yaml`.
3. Add the kind's endpoint to `app.py` (see `contracts/<kind>.yaml`), logic in `service.py`, models in `schemas.py`.
   Errors are always `{code, message, retryable}`; never put document content in a log line or a message.
4. Write the module's tests in `tests/` first, then make them pass.
5. Run it and the contract suite against it (below). A module is accepted when the suite passes.

## Deploy (B11)

A client is a folder of config under `clients/<id>/` (`clients/example-client/README.md` explains every setting; real
bundles stay outside the repo, and `clients/*/core.env` and `clients/*/secrets/` are git-ignored). `deploy/` holds
`install_client.sh` (validates, then installs users, code, venv, config, systemd units and the retention timer; `--dry-run`
previews), the templated systemd units, the Caddyfile and `RUNBOOK.md`, the exact steps for the Oracle VM, the VM benchmark
and the verification checklist. On the VM the code is in `/opt/lipiparse` with its own venv, not `backend/.venv`.
`tests/test_two_clients.py` and `deploy/test_two_clients.sh` check the bundles and deploy files locally; the VM steps are
not covered by any test.

## Layering rule

**`core/` must never import `modules/`.** The core talks to modules over HTTP only, so any module (in any language)
can be swapped without touching the core. `python ci/check_layering.py` exits 1 if any file under `core/` imports
`modules` (also `backend.modules`, also imports inside functions). It runs in CI.

## Setup

Python 3.12. From `backend/`:

```
python -m venv .venv
.venv/Scripts/python -m pip install --index-url https://pypi.org/simple -r requirements-dev.txt     # Windows
.venv/bin/python -m pip install --index-url https://pypi.org/simple -r requirements-dev.txt         # Linux, macOS
```

Pass `--index-url` explicitly if your pip is pointed at a private index; never commit a file with an internal hostname.

## Run

All commands from `backend/`. Modules bind `127.0.0.1` only.

```
uvicorn --factory modules.<name>.app:create_app --host 127.0.0.1 --port 8101      # a module
python -m contracts.stubs --kind ocr --port 8101                                    # a stub of a kind
python -m contracts.stubs --kind ocr --port 8101 --broken no_manifest               # a broken stub (no_manifest | bad_error_shape | wrong_version)
```

## Test

All commands from `backend/` (use the venv's `python`):

```
python -m pytest                                                        # everything: backend tests, contract suite over stubs, module tests
python -m pytest contracts/tests -q                                     # contract suite over the built-in stub of every kind
python -m pytest contracts/tests --base-url http://127.0.0.1:8101 --kind ocr     # contract suite against a running module (ocr|document|export|policy|compare)
python -m pytest modules/<name>/tests                                   # one module's own tests
python ci/check_layering.py                                             # exit 1 if core imports modules
```

The contract suite is the definition of "correct": it checks `/health`, `/manifest` (with `contract_version`), the error shape,
and the kind's endpoint, validating responses against the OpenAPI files in `contracts/`. `tests/test_contract_suite.py`
proves it fails against a stub without `/manifest`, with a wrong error shape and with a wrong `contract_version`.
