# core

The one process that owns identity, files, jobs and the SQLite database (PRD 8.3). It knows nothing about document
types or business rules and never imports `modules/`; it reaches modules over HTTP through the registry.

## Files

| File | What |
|---|---|
| `app.py` | `create_app(config=None) -> FastAPI`: error shape, CORS, `/public-config`, `/status`, mounts the job routes |
| `jobs.py` | `/jobs` routes (thin), `ApiError`, the `caller` auth dependency, `public_job()` (the JSON the frontend reads) |
| `store.py` | `Store` and `Job`: the only code that touches SQLite and the tenant file folders; every tenant query takes `client_id` |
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
  document.bank: http://127.0.0.1:8102
  export: http://127.0.0.1:8104
  policy: http://127.0.0.1:8105           # optional; absent means every action is allowed
pipelines:                                # used from B3: document type -> steps in order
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

Job status: `queued`, `running`, `done`, `failed`. Nothing runs a job yet; the worker (B3) takes jobs with
`Store.claim_next_job()`, which serves tenants round-robin (the tenant served longest ago goes next).

## Test

```
python -m pytest tests/test_tenancy.py -q
```
