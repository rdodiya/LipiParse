# LipiParse Backend Implementation Plan

> **Status (25 Dec 2026, task level from the PRD section 0.4 table, checked against git log and the tree; step checkboxes not verified, so none ticked):** Done for B1 to B4, B6 to B10 (with changes below); Changed for B5, B11 to B15. Pending: none of these tasks is entirely pending.
> - **Changed:** B5 is a generic table module with three checks, not the bank-statement balance rule; B8 is local storage only, no S3 adapter; B11 is checked locally but never installed on a server; B12 to B15 are partly built (Drive partly, page packs and annual plan have no payment or prices, no time cap on the trial).
> - **Commits (examples):** contracts `606b591`; export `02fe6d3`; extraction fixes `c4ca537`; deploy bundle `d1f7ef7`.
> - **Not verified:** the red and green run steps and the VM steps; left unticked.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A multi-tenant FastAPI core plus replaceable HTTP modules (OCR, document, export, policy, compare) that run locally first and later on the 1 GB Oracle VM, serving the frontend in `2026-12-19-lipiparse-frontend.md`.

**Architecture:** One core process owns identity, files, jobs, the SQLite database and the pipeline. Modules are separate processes on `127.0.0.1` behind one versioned HTTP contract (`ca-extract/1`) and one contract test suite. Everything that varies with the business model lives in `policy` modules.

**Tech Stack:** Python 3.x, FastAPI + Uvicorn, SQLite (WAL, FTS5), openpyxl, `pikepdf` or `qpdf`, LiteParse + OCRia-nano-1.5 (CPU), pytest, systemd, Caddy, cron + `flock`.

**Spec:** `docs/ca-doc-extractor-prd-v0.5 (1).md`. **This plan does not repeat the PRD's per-task file lists and checks; section 12.1 of the PRD is the task definition (Tasks 1 to 16).** This plan adds what the PRD leaves open: the order, the missing endpoints the frontend needs, the test-first steps, and where the two plans meet.

## Global Constraints

- Contract version string `ca-extract/1` (PRD 12.1). Python 3.x with FastAPI. Modules bind `127.0.0.1` only (PRD 8.1).
- Only the core owns the database and file store; modules take bytes or JSON and return JSON (PRD 8.1).
- `core/` imports nothing from `modules/` (CI check, PRD 8.3).
- No document content in logs; audit rows hold who, when, module, result only (PRD 8.3, 10).
- Every job, file, party and audit row carries `client_id`; every query is scoped by it; cross-tenant tests are mandatory (PRD 8.5).
- Error body `{code, message, retryable}`; the core retries only `retryable` (PRD 8.2).
- Stored files: gzip, lossless, byte-identical on read; retention 30 days, history-off 7-day grace, demo files 24 hours (PRD 10.1, 5).
- All file access goes through the storage adapter `put/get/delete/list` (PRD 10.1).
- Constraints from PRD 7: no Docker, no Redis, no headless Chrome, no local models besides OCRia-nano; one step built and approved at a time.
- Development is local first; the VM benchmark (step 0) must run before launch (PRD question 3).
- Licence gate: do not charge for the OCR-based service before LlamaIndex's written answer, or run on Tesseract behind the `ocr` contract (PRD 9, 13).

## API additions (agreed here, used by the frontend plan)

The PRD names most endpoints but not these. They are defined now so both sides build to the same shape.

| Endpoint | Purpose | Notes |
|---|---|---|
| `GET /public-config` | Runtime settings for the frontend | `{brand:{name}, googleClientId, documentTypes[], limits:{maxPages,maxFileMb}, screens[], plans?}`; public, no token; allowed origin only |
| `GET /jobs/{id}/export?format=xlsx\|csv\|md` | Render the latest revision | Calls the `export` module; applies `policy` watermark and row limits |
| `GET /parties`, `POST /parties {name}` | Client workspaces | Scoped by `client_id` |
| `POST /jobs` form fields | `file`, `party_id?`, `password?` | Password used in memory only |
| Error codes | `unauthorized` 401, `stale_revision` 409, `password_required` 422, `password_wrong` 422, `page_limit` 422, `file_too_large` 413, `trial_exhausted` 402, `key_expired` 401 | Same `{code,message,retryable}` shape |

## Review Focus

1. A module is down mid-job: the job fails with a clear message, no files lost, the queue continues (Task B3).
2. Two tenants upload at once: both queued, served round-robin, neither can read the other's job (Task B2).
3. Corrupt PDF, password-protected PDF, or a file over the page limit: a specific error code, never a 500 (Tasks B4, B10).
4. A module returns an unsupported `contract_version`: the core refuses it and reports it in `/status` (Task B2).
5. Google token expires during a long job: the job completes; the next API call returns 401, not data loss (Task B7).

---

## Order of work

| Milestone | Tasks | Result |
|---|---|---|
| **A: local end to end** | B1 to B6 | Frontend dev against the real core on a laptop: upload, OCR, parse, export |
| **B: usable product** | B7 to B10 | Login, limits, history, revisions, parties, locked PDFs |
| **C: on the VM** | B11 | Benchmark, systemd, Caddy, CORS to the Pages origin |
| **D: PRD "adopt" features** | B12 to B15 | Drive, templates, ledger compare, plans |

### Task B1: Contracts, contract tests, layering check (PRD Task 1)

**Status: Done** (commit `606b591`; PRD adds a `compare` kind).

**Files:** `contracts/*.yaml`, `contracts/tests/`, `ci/check_layering.py`, `.github/workflows/backend.yml`

**Interfaces:** Produces `pytest contracts/tests --base-url <url> --kind ocr|document|export|policy|compare` and `python ci/check_layering.py` (exit 1 if any file in `core/` imports `modules`).

- [ ] **Step 1: Write failing tests.** `test_manifest_required` (stub server without `/manifest` fails the suite); `test_error_shape` (a module error response has `code`, `message`, `retryable`); `check_layering` test with a fixture file that imports `modules.x` expecting exit 1.
- [ ] **Step 2: Run to confirm failure.** Run: `pytest contracts/tests -q`. Expected: FAIL (no stub, no suite).
- [ ] **Step 3: Write the OpenAPI files and suite per PRD 8.2**, plus a stub server per kind in `contracts/stubs/`.
- [ ] **Step 4: Run to confirm pass.** Expected: PASS against stubs; FAIL against the broken stub.
- [ ] **Step 5: Add `backend.yml`** running contract tests and the layering check on every push touching `contracts/`, `core/`, `modules/`.
- [ ] **Step 6: Commit** (`feat: contracts and contract tests`).

### Task B2: Core skeleton, tenancy, public config (PRD Task 2)

**Status: Done.**

**Files:** `core/app.py`, `core/registry.py`, `core/jobs.py`, `core/store.py`, `core/policy_client.py`, `core/config.py`, `tests/test_tenancy.py`

**Interfaces:**
- Produces: `load_registry(path: str) -> Registry`; `Registry.check() -> dict[str, ModuleStatus]` (refuses modules with an unsupported `contract_version`); `GET /status`; `GET /public-config`; `POST /jobs`, `GET /jobs/{id}`; CORS allows only the origin in `core.env` (`CORS_ORIGIN`).
- Auth in this task: a dev token map `dev-token -> (client_id="dev", user="dev@local")`, replaced in B7.

- [ ] **Step 1: Write failing tests.** `test_job_of_other_tenant_is_404`; `test_list_never_returns_other_tenant_jobs`; `test_delete_other_tenant_job_is_404`; `test_queue_serves_tenants_round_robin` (tenant A queues 3, B queues 1; B's job runs second); `test_unsupported_contract_version_is_refused_and_reported` (Review Focus 4); `test_policy_unconfigured_allows`; `test_policy_deny_returns_reason`; `test_cors_rejects_other_origin`; `test_public_config_shape`.
- [ ] **Step 2: Run to confirm failure.** Run: `pytest tests/test_tenancy.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement the signatures above.** Tenant scoping lives in one place, `core/store.py` (every query takes `client_id`); no route builds its own SQL.
- [ ] **Step 4: Run to confirm pass.** Expected: PASS.
- [ ] **Step 5: Commit** (`feat(core): skeleton, tenancy, round-robin queue`).

### Task B3: Pipeline runner and worker (PRD Task 3)

**Status: Done.**

**Files:** `core/pipeline.py`, `core/worker.py`, `tests/test_pipeline.py`

**Interfaces:** `run_pipeline(job: Job, steps: list[Step]) -> JobResult`; steps come from `modules.yaml`; the worker runs one job at a time.

- [ ] **Step 1: Write failing tests.** `test_three_step_pipeline_over_stubs_produces_result`; `test_non_retryable_error_fails_job_once`; `test_retryable_error_retries_then_succeeds`; `test_module_down_fails_job_with_message_and_keeps_file` (Review Focus 1); `test_worker_continues_after_failed_job`.
- [ ] **Step 2: Run to confirm failure**, **Step 3: implement**, **Step 4: run to confirm pass** (`pytest tests/test_pipeline.py -q`), **Step 5: commit** (`feat(core): pipeline and worker`).

### Task B4: OCR module and benchmark (PRD Task 4)

**Status: Done.** Tesseract is the engine; the VM benchmark run is pending (PRD 0.4).

**Files:** `modules/ocr_liteparse/app.py`, `context.md`

- [ ] **Step 1:** Run `pytest contracts/tests --base-url http://127.0.0.1:8101 --kind ocr` and watch it fail (no server).
- [ ] **Step 2: Implement `POST /extract`** returning pages with text blocks and positions, wrapping LiteParse + OCRia-nano behind the contract so Tesseract can replace it (PRD 9). A corrupt PDF returns `{code:'corrupt_file', retryable:false}` (Review Focus 3).
- [ ] **Step 3:** Run the contract suite; Expected: PASS. Add `test_corrupt_pdf_returns_corrupt_file`.
- [ ] **Step 4:** Run 20 sample pages including Gujarati and Hindi; write seconds per page and peak memory into `context.md` (this is PRD step 0, locally; repeat on the VM in B11).
- [ ] **Step 5: Commit** (`feat(ocr): liteparse module and first benchmark`).

### Task B5: Generic table document module (PRD Task 5, first release scope)

**Status: Changed (partly).** Generic table module with three checks (`empty_table`, `ragged_row`, `blank_row`) exists; the bank-statement balance rule was not built.

The PRD's first release is three conversions, so the first `document` module is a generic table parser, not the bank/GST validators. Those are later `document` modules on the same contract.

**Files:** `modules/doc_table/app.py`, `modules/doc_table/rules.py`

**Interfaces:** `POST /parse` (OCR output -> `{columns:[{field,header}], rows:[...]}`), `POST /validate` (returns `checks:[{id,ok,message,row?}]`; for the generic module: empty rows and ragged rows are checks).

- [ ] **Step 1: Write failing tests.** Contract suite `--kind document`; `test_ragged_row_is_failed_check`; `test_table_with_three_columns_parses_three_columns`.
- [ ] **Step 2 to 4:** run to fail, implement, run to pass. **Step 5:** commit (`feat(doc): generic table module`).
- [ ] **Later (not this milestone):** `doc_bank` with the running-balance check, written test-first from PRD section 4, once a real bank PDF set exists (PRD question 5/16).

### Task B6: Export module and export endpoint (PRD Task 6 + `/jobs/{id}/export`)

**Status: Done.** Commit `02fe6d3`. **Changed:** also `md` export; limits and watermark are options.

**Files:** `modules/export_xlsx/app.py`, `core/routes_export.py`

**Interfaces:** `POST /render {rows, columns, format: 'xlsx'|'csv'|'md', options:{watermark?, max_rows?}} -> bytes`; core `GET /jobs/{id}/export?format=` renders the **latest revision** (B9 adds revisions; until then revision 1).

- [ ] **Step 1: Write failing tests.** `test_max_rows_5_gives_five_data_rows`; `test_md_output_has_header_row_and_separator`; `test_export_endpoint_other_tenant_404`; `test_export_uses_policy_limits_when_policy_configured`.
- [ ] **Steps 2 to 4:** fail, implement, pass. **Step 5:** commit.
- [ ] **Milestone A check:** start core + 3 modules locally, point the frontend's `public/config.json` at `http://localhost:8000` with dev token, and run the frontend e2e job flow against the real core (not the mock). Expected: PASS.

### Task B7: Identity, demo limits, retention (PRD Task 8)

**Status: Done.** Google verification tested with fakes only.

**Files:** `core/identity.py`, `modules/policy_demo/app.py`, `core/retention.py`, cron entry

**Interfaces:** `verify_google_token(id_token: str) -> Caller{client_id, user_id, email}`; `policy_demo` enforces 2 lifetime scans, 3 pages each, 3 per IP per day; `run_retention(now) -> RetentionReport`.

- [ ] **Step 1: Write failing tests.** `test_third_demo_scan_refused_with_trial_exhausted`; `test_policy_removed_allows_scan`; `test_demo_files_deleted_after_24h`; `test_expired_google_token_returns_401_unauthorized_not_500` (Review Focus 5); `test_job_survives_token_expiry_mid_run` (token checked at request time only).
- [ ] **Steps 2 to 4:** fail, implement, pass. **Step 5:** commit.

### Task B8: Storage adapter, history, settings, search (PRD Task 10)

**Status: Changed.** History, settings and search are done; local storage only, no S3 adapter.

**Files:** `core/storage.py`, `core/history.py`, `core/settings.py`, `core/search.py`

**Interfaces:** `Storage.put(key: str, data: bytes) -> None`, `get(key) -> bytes`, `delete(key) -> None`, `list(prefix) -> list[str]`; `LocalStorage` now. `GET /jobs`, `GET /jobs/{id}/file`, `PUT /me/settings {keep_history}`, `GET /search?q=`.

- [ ] **Step 1: Write failing tests** (the PRD's check, split): `test_stored_file_roundtrip_is_byte_identical`; `test_job_older_than_30_days_removed`; `test_history_off_keeps_7_days_then_deletes_files_results_and_fts_rows`; `test_history_back_on_within_7_days_cancels_deletion`; `test_deletion_writes_audit_row_without_content`; `test_search_is_scoped_by_client_and_user`; `test_search_rows_deleted_with_file`; `test_other_tenant_untouched_by_retention`.
- [ ] **Steps 2 to 4:** fail, implement, pass. **Step 5:** commit.

### Task B9: Result revisions (PRD Task 11, server side)

**Status: Done** (PRD 0.1 "Implemented"; revision tests were not re-run in this review).

**Files:** `core/results.py`

**Interfaces:** `GET /jobs/{id}/result -> JobResult`, `PATCH /jobs/{id}/result {base_revision, rows} -> JobResult`; revision 1 is the OCR output and is never overwritten; `409 stale_revision` when `base_revision` is not the latest.

- [ ] **Step 1: Write failing tests.** `test_patch_creates_revision_2_and_keeps_1`; `test_stale_base_revision_is_409_stale_revision`; `test_export_renders_latest_revision`; `test_edited_by_user_true_after_patch`.
- [ ] **Steps 2 to 4:** fail, implement, pass. **Step 5:** commit.

### Task B10: Parties and password-protected PDFs (PRD Task 13)

**Status: Done.** **Changed:** Drive party sub-folders not built.

**Files:** `core/parties.py`, `core/pdf_unlock.py`

**Interfaces:** `unlock_pdf(data: bytes, password: str) -> bytes`; error codes `password_required`, `password_wrong`.

- [ ] **Step 1: Write failing tests.** `test_locked_pdf_without_password_is_password_required`; `test_right_password_unlocks`; `test_wrong_password_is_password_wrong`; `test_password_not_in_db_or_logs` (scan log and DB for the string); `test_party_of_other_tenant_not_visible`; `test_history_filters_by_party`; `test_page_limit_error_code` (Review Focus 3).
- [ ] **Steps 2 to 4:** fail, implement, pass. **Step 5:** commit.
- [ ] **Milestone B check:** frontend e2e (including login with a test Google token stub, history and password flow) passes against the real core.

### Task B11: Per-client bundle and VM deployment (PRD Task 9 + step 0 on the VM)

**Status: Changed (partly).** Bundle checked locally (commit `d1f7ef7`); never installed on a server. VM steps pending.

**Files:** `clients/<client-id>/*`, `deploy/install_client.sh`, `deploy/*.service`, `deploy/Caddyfile`

- [ ] **Step 1: Write failing check** `deploy/test_two_clients.sh`: two client folders point `document.bank` (or `document.table`) at different URLs and the core registry reports each.
- [ ] **Step 2: Implement** `install_client.sh` (copies `modules.yaml`, `core.env`, installs systemd units with `MemoryMax`), the Caddyfile (`encode zstd gzip`, API only, TLS) and CORS set to the Pages origin (`https://<user>.github.io` or the custom domain).
- [ ] **Step 3: On the VM:** install, run the B4 benchmark again, record idle memory per process and pages/hour in `context.md` (PRD questions 7, 9, 17). If five modules plus OCR exceed 1 GB, merge low-use modules into one process (contract unchanged).
- [ ] **Step 4: Verify** from the deployed GitHub Pages site: login, upload, export work against the VM; a request from another origin is rejected.
- [ ] **Step 5: Commit** (`feat(deploy): client bundle, systemd, Caddy`).

### Tasks B12 to B15: Adopt features (PRD Tasks 12, 14, 15, 16)

**Status: Changed (partly).** B12 Drive save partly (no party sub-folders); B13 parties done; B14 saved templates done (screen off by default); B15 Audit Ledger compare done (screen off by default); page-capped trial is in, but page packs and annual plan have no payment or prices and there is no time cap.

Build in this order, each test-first with the checks in the PRD task, each its own commit:

- **B12 Google Drive (PRD 12):** `core/drive.py`, `core/drive_worker.py`; refresh token stored **encrypted**; up to 3 retries; a failed upload never fails the export; `drive.file` scope only. Tests: `test_failed_drive_upload_does_not_fail_export`, `test_disconnect_deletes_token`, `test_token_not_in_logs`.
- **B13 Templates (PRD 14):** `core/templates.py`. Tests: `test_template_applies_same_mapping_to_second_file`, `test_template_of_other_party_not_visible`.
- **B14 Ledger compare (PRD 15):** `modules/compare_ledger`, `contracts/compare.yaml`. Tests: `test_four_buckets_from_fixtures`, `test_period_mismatch_warning`.
- **B15 Plans (PRD 16):** `modules/policy_plans`. Tests: `test_trial_page_cap_refuses_with_trial_exhausted`, `test_pack_raises_cap`, `test_annual_plan_removes_cap`, `test_prices_come_from_config`.

---

## Self-Review

- **Spec coverage:** PRD Tasks 1 to 16 map to B1, B2, B3, B4, B5, B6, B7 (Task 8), B11 (Task 9), B8 (Task 10), B9 (Task 11), B12 (Task 12), B10 (Task 13), B13 to B15 (Tasks 14 to 16). The PRD's review-focus list is Review Focus 1 to 5 plus the corrupt-file and page-limit cases inside B4 and B10. Not planned here by design (PRD 8.6, 8.5.1): private-client `identity` module, on-premises deployment, Tally export, Recon AI.
- **Type consistency:** `JobResult`, `Check` and error codes match the frontend plan (Tasks 2, 4, 6).
- **Open before launch (not code):** LlamaIndex written permission (PRD 9), Google OAuth verification for Drive (question 20), real sample PDFs and a redaction rule (question 16).
- **Proportion:** this plan is deliberately thin on tasks the PRD already defines in detail; executors read both documents.
