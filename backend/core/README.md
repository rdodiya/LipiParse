# core

The one process that owns identity, files, jobs and the SQLite database (PRD 8.3). It knows nothing about document
types or business rules and never imports `modules/`; it reaches modules over HTTP through the registry.

## Files

| File | What |
|---|---|
| `app.py` | `create_app(config=None) -> FastAPI`: error shape, CORS, `/public-config`, `/status`, mounts the job routes |
| `jobs.py` | `/jobs` routes (thin), `ApiError`, the `caller` auth dependency, `public_job()` (the JSON the frontend reads) |
| `store.py` | `Store` and `Job`: the only code that touches SQLite and the tenant file folders; every tenant query takes `client_id` |
| `pipeline.py` | `run_pipeline(job, steps, data) -> JobResult`: runs the steps over HTTP, retries only `retryable` errors |
| `worker.py` | `run_once(store, registry)` and the `python -m core.worker` loop: one job at a time |
| `results.py` | `JobResult`: `{revision, edited_by_user, columns, rows, checks}` (what `GET /jobs/{id}/result` returns) |
| `routes_export.py` | `GET /jobs/{id}/export`: renders the latest revision through the `export` module |
| `registry.py` | `load_registry(path) -> Registry`, `Registry.check() -> dict[str, ModuleStatus]`, `Registry.url(name)` |
| `policy_client.py` | `PolicyClient.authorize(...) -> Decision`: allow when no `policy` module is configured |
| `config.py` | `Config`, `load_config()`: reads `core.env`, then the environment |

## Config

`load_config()` reads `core.env` (`KEY=VALUE` lines, `#` comments; path overridable with `CORE_ENV`), then the
process environment, which wins.

| Variable | Default | Meaning |
|---|---|---|
| `CORS_ORIGIN` | `http://localhost:3000` | The only browser origin allowed. A request with any other `Origin` gets `403 forbidden_origin` |
| `DATA_DIR` | `data` | `core.db` (SQLite, WAL) and `files/<client_id>/<job_id>` |
| `MODULES_FILE` | `modules.yaml` | The registry file (below). Missing file: no modules, no policy |
| `PUBLIC_CONFIG_FILE` | (built-in defaults) | JSON served at `GET /public-config` |
| `CORE_ENV` | `core.env` | Where to read the env file |

Auth until B7: a fixed token map, `dev-token -> (client_id "dev", user "dev@local")` (`config.DEV_TOKENS`). Send
`Authorization: Bearer dev-token`. Missing or unknown token: `401 unauthorized`.

## Run

From `backend/`:

```
uvicorn --factory core.app:create_app --host 127.0.0.1 --port 8000
```

With the frontend: `CORS_ORIGIN=http://localhost:3000` (the default) and point `frontend/public/config.json` `apiBase`
at `http://localhost:8000`.

## modules.yaml

```yaml
modules:                                  # name -> base URL; names are free, the kind comes from /manifest
  ocr: http://127.0.0.1:8101
  document.table: http://127.0.0.1:8102   # modules/doc_table, document type `table`
  document.bank: http://127.0.0.1:8104    # a later module
  export: http://127.0.0.1:8103           # modules/export_xlsx; the name must be `export`
  policy: http://127.0.0.1:8105           # optional; absent means every action is allowed
pipelines:                                # document type -> steps in order (the worker uses the first one for now)
  table: [ocr, document.table, export]
  bank_statement: [ocr, document.bank, export]
```

`Registry.check()` calls `/health` and `/manifest` on each module (at startup and on every `GET /status`). Status is
`ok`, `down` or `refused`. A module whose `contract_version` is not `ca-extract/1` is **refused**: `Registry.url(name)`
raises `LookupError` for it and `/status` reports the reason. A refused or unreachable policy module denies
(`policy_unavailable`, 503) rather than allowing.

## API so far

Errors are always `{code, message, retryable}`.

| Method and path | Auth | Notes |
|---|---|---|
| `GET /public-config` | none | `{brand:{name}, googleClientId, devLogin, documentTypes[], limits:{maxPages,maxFileMb}, screens[], plans?}` |
| `GET /status` | none | `{core:"ok", modules:{name:{name,url,status,kind,version,contract_version,error}}}` |
| `POST /jobs` | Bearer | multipart `file`, `party_id?`, `password?` (never stored). Policy `authorize` first: a denial returns the policy's reason as `code` (`trial_exhausted` 402, other reasons 403). Over `limits.maxFileMb`: `413 file_too_large`. Stores the file and a `queued` job |
| `GET /jobs?party_id=` | Bearer | The caller's tenant's jobs, newest first |
| `GET /jobs/{id}` | Bearer | `{id, status, name, party_id, created_at, edited_by_user, error?}`; another tenant's job is `404` |
| `DELETE /jobs/{id}` | Bearer | `204`; removes the row and the file; another tenant's job is `404` |
| `GET /jobs/{id}/file` | Bearer | The original upload as an attachment |
| `GET /jobs/{id}/result?revision=` | Bearer | `JobResult` of the latest (or the given) revision. `409 not_ready` (retryable) while `queued`/`running`, `409 job_failed` with the job's message when failed, `404` for another tenant's job or an unknown revision |
| `GET /jobs/{id}/export?format=xlsx\|csv\|md` | Bearer | The latest revision as a file (`Content-Disposition: attachment; filename*=UTF-8''<job name, extension swapped>`, exposed to the browser by CORS). Another tenant's job: `404`. Not finished: `409 not_ready` (retryable); failed: `409 job_failed`. Missing or unknown `format`: `422 invalid_request`. Policy `authorize(action='export')` runs first: a denial returns its reason as `code` (like job create); its `limits.max_rows` and `limits.watermark` are passed to the module as render options. Export module not configured, down, slow or refused: `503 module_unavailable` (retryable). A module refusal (`too_many_rows`, ...) is passed on with its own code |

Job status: `queued`, `running`, `done`, `failed`. The worker takes jobs with `Store.claim_next_job()`, which serves
tenants round-robin (the tenant served longest ago goes next), and ends each with `Store.finish_job()`.

## Pipeline and worker

Run the worker as its own process next to the core, from `backend/`, with the same `core.env` and `DATA_DIR`:

```
python -m core.worker
```

For each job the worker re-checks the registry, then runs the pipeline's steps in order:

| Step kind | Call | Output |
|---|---|---|
| `ocr` | `POST /extract` with the file bytes | pages with blocks |
| `document` | `POST /parse` then `POST /validate` | `columns`, `rows`, `checks` |
| `export` | none: rendered on demand from the latest revision (B6) | |

The result is saved as revision 1 (`Store.save_result`; an existing revision is never overwritten) and the job becomes
`done`. A pipeline without a `document` step fails with `pipeline_misconfigured`.

- **Retries:** only errors whose body has `retryable: true` are retried: 3 attempts, pauses of `backoff`, `2*backoff`
  seconds (default 0.5). Any other error fails the job at once with the module's own `code` and `message`.
- **Module down, slow or unreadable:** the job fails (`module_unavailable`, `module_timeout`, `module_error`,
  `module_refused`) with a message naming the module. The uploaded file is never touched, so nothing is lost.
- **A crash inside the worker** fails that one job (`internal_error`, generic message) and the loop carries on.
- **Logs** carry job ids, codes and exception types, never document content or module messages.
- The pipeline used is the first one in `modules.yaml`: uploads carry no document type yet.
- `run_once(store, registry, sleep=..., backoff=..., attempts=..., timeout=...)` runs a single job and returns `False`
  when the queue is empty; tests call it directly.

## Run the whole stack locally

Six processes, each in its own terminal, all from `backend/` (use `.venv/Scripts/python`; on Linux and macOS `.venv/bin/python`).
`modules.yaml` and `core.env` are git-ignored; create them first:

```
# modules.yaml
modules:
  ocr: http://127.0.0.1:8101
  document.table: http://127.0.0.1:8102
  export: http://127.0.0.1:8103
pipelines:
  table: [ocr, document.table, export]

# core.env
CORS_ORIGIN=http://localhost:3000
DATA_DIR=data
MODULES_FILE=modules.yaml
```

```
python -m uvicorn --factory modules.ocr_liteparse.app:create_app --host 127.0.0.1 --port 8101
python -m uvicorn --factory modules.doc_table.app:create_app --host 127.0.0.1 --port 8102
python -m uvicorn --factory modules.export_xlsx.app:create_app --host 127.0.0.1 --port 8103
python -m uvicorn --factory core.app:create_app --host 127.0.0.1 --port 8000
python -m core.worker
```

Check `GET http://127.0.0.1:8000/status` (every module `ok`), then upload, poll and export with the dev token:

```
curl -H "Authorization: Bearer dev-token" -F file=@statement.pdf http://127.0.0.1:8000/jobs          # -> {"id": ..., "status": "queued"}
curl -H "Authorization: Bearer dev-token" http://127.0.0.1:8000/jobs/<id>                            # until "status": "done"
curl -H "Authorization: Bearer dev-token" http://127.0.0.1:8000/jobs/<id>/result
curl -H "Authorization: Bearer dev-token" "http://127.0.0.1:8000/jobs/<id>/export?format=xlsx" -o statement.xlsx
```

The frontend (`frontend/public/config.json` has `apiBase` `http://localhost:8000`; serve the built site with
`node scripts/serve-out.mjs --port 3000 --base /LipiParse` from `frontend/`) signs in with "Continue as dev user", which
sends `dev-token`. The core has no `/parties`, `/search`, `/me/*`, `/templates`, `/compare` or result PATCH yet (B8 to B10);
those screens get a 404 until then.

## Test

```
python -m pytest tests/test_tenancy.py tests/test_pipeline.py tests/test_export.py -q
```
