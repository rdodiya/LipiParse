# core

The one process that owns identity, files, jobs and the encrypted SQLite database (PRD 8.3). It knows nothing about document
types or business rules and never imports `modules/`; it reaches modules over HTTP through the registry.

## Files

| File | What |
|---|---|
| `app.py` | `create_app(config=None) -> FastAPI`: error shape, CORS, `/public-config`, `/status`, mounts the job routes |
| `jobs.py` | `/jobs` routes (thin), `ApiError`, the `caller` auth dependency, `public_job()` (the JSON the frontend reads) |
| `store.py` | `Store` and `Job`: the only code that touches the database and (through `storage.py`) the tenant files; `connect()` opens `core.db` with SQLCipher under a key derived from `FILE_KEY` (`db_keys`); every tenant query takes `client_id` |
| `parties.py` | `GET /parties`, `POST /parties {name}`: a tenant's client workspaces; `clean_name` holds the name rules |
| `templates.py` | `/templates` routes, `apply_mapping(columns, rows, mapping)` and `use_template(...)` (the worker's call): saved column mappings, see Templates below |
| `pdf_unlock.py` | `unlock_pdf(data, password) -> bytes` and `open_pdf(...) -> (bytes, pages)`: opens a locked PDF in memory with pypdf; `PdfError` `password_required` / `password_wrong` / `corrupt_file` / `pdf_too_complex`. `open_pdf_isolated` (what `POST /jobs` calls) does the same in a child process with a timeout and a memory limit |
| `word.py` | `word_kind(data) -> "docx" \| "too_big" \| "macro" \| "legacy" \| None`: is an upload a Word .docx, by its zip directory (nothing unpacked); `too_big` is a docx whose declared parts pass the OCR module's limits (500 parts, 64 MB unpacked, 8 MB per XML part) |
| `storage.py` | `Storage` protocol (`put/get/delete/list`) and `LocalStorage(root, file_key)`: gzip then AES-256-GCM at rest (`FILE_KEY`), strict keys `<client_id>/<job_id>` |
| `encrypt_files.py` | `python -m core.encrypt_files`: converts files written before encryption (`.gz` or raw) to `.enc`; see Storage |
| `history.py` | The per-user `keep_history` rule: 7-day grace when off, `delete_after`, candidates for retention |
| `settings.py` | `GET /me/settings`, `PUT /me/settings` |
| `search.py` | `GET /search`, `reindex(store, client_id, job_id)`, `fts_query(q)` (user text to a safe FTS5 expression) |
| `pipeline.py` | `run_pipeline(job, steps, data) -> JobResult`: runs the steps over HTTP, retries only `retryable` errors |
| `worker.py` | `run_once(store, registry)` and the `python -m core.worker` loop: one job at a time |
| `results.py` | `JobResult`: `{revision, edited_by_user, columns, rows, checks}` (what `GET /jobs/{id}/result` returns); `parse_edit`, the strict reader of a PATCH body, and its ceilings |
| `routes_results.py` | `GET` and `PATCH /jobs/{id}/result`: reading a revision and saving an edit as the next one |
| `routes_export.py` | `GET /jobs/{id}/export`: renders the latest revision through the `export` module |
| `routes_compare.py` | `POST /compare`: `pick_columns` (headers to date/amount/narration), `ledger_of`, the `compare` module call, the frontend's shape |
| `registry.py` | `load_registry(path) -> Registry`, `Registry.check() -> dict[str, ModuleStatus]`, `Registry.url(name)` |
| `policy_client.py` | `PolicyClient.authorize(..., email=, ip=) -> Decision` before a job, `PolicyClient.usage(...)` after, `PolicyClient.balance(...)` for `/me/plan`: allow when no `policy` module is configured |
| `plan.py` | `GET /me/plan` |
| `identity.py` | `verify_google_token(id_token, config, transport) -> Caller{client_id, user_id, email}`, `client_ip(request, trusted_proxies)` |
| `ratelimit.py` | `RateLimiter` (fixed window, bounded memory), `RateLimitMiddleware` (per IP), `RateLimited` / `too_many` (the 429): see Rate limiting |
| `backup_db.py` | `python -m core.backup_db core DEST \| sqlite DEST SRC... \| verify DB`: consistent copies of `core.db` (still encrypted) and the policy databases through SQLite's online backup API, for `deploy/backup_client.sh` (see `deploy/RUNBOOK.md`, "Backups and restore") |
| `retention.py` | `run_retention(now) -> RetentionReport` and the `python -m core.retention` CLI |
| `config.py` | `Config`, `load_config()`: reads `core.env`, then the environment; `drive_problem(config)` |
| `drive.py` | Google Drive: `DriveClient` protocol, `HttpDriveClient` (OAuth + Drive v3 over httpx), `keys(config)` (Fernet), the `/me/drive/*` and `/jobs/{id}/drive/retry` routes |
| `drive_worker.py` | `run_once(store, registry, client, fernet)`: one pending Drive save with retries (run by the worker) |

## Config

`load_config()` reads `core.env` (`KEY=VALUE` lines, `#` comments; path overridable with `CORE_ENV`), then the
process environment, which wins.

| Variable | Default | Meaning |
|---|---|---|
| `CORS_ORIGIN` | `http://localhost:3000` | The only browser origin allowed. A request with any other `Origin` gets `403 forbidden_origin` |
| `DATA_DIR` | `data` | `core.db` (SQLCipher: encrypted SQLite, WAL) and `files/<client_id>/<job_id>.enc` |
| `FILE_KEY` | (empty) | **Required.** AES-256 key(s) that encrypt every stored file: 32 random bytes as urlsafe base64 (44 characters), comma separated for rotation (the first encrypts, all decrypt). Generate: `python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`. A secret: `core.env` only, never committed, never logged. Missing or malformed: the core, the worker and retention refuse to start, naming the variable. **Lost key = lost database and files**: keep a copy apart from the backups. The database key is derived from the first key (HMAC-SHA256), so one `FILE_KEY` protects both. The `sqlite3` command-line tool cannot read `core.db` |
| `MODULES_FILE` | `modules.yaml` | The registry file (below). Missing file: no modules, no policy |
| `PUBLIC_CONFIG_FILE` | (built-in defaults) | JSON served at `GET /public-config`; `googleClientId` and `devLogin` in it are always replaced by `GOOGLE_CLIENT_ID` and `DEV_LOGIN`. Its optional `plans` block is served as it is (see Plans below) |
| `CORE_ENV` | `core.env` | Where to read the env file |
| `GOOGLE_CLIENT_ID` | (empty) | The OAuth client id: the only accepted token audience, and `googleClientId` in `/public-config`. Empty: every Google token is refused (`401`) |
| `ALLOWED_EMAIL_DOMAINS` | (empty) | Comma-separated Google Workspace domains accepted, for example `firm.example`: the token's `hd` claim must equal one of them (the email domain alone is not enough). `*` accepts any verified Google account (the public demo; then list the tenant in `DEMO_CLIENT_IDS`) |
| `ALLOWED_EMAILS` | (empty) | Comma-separated single addresses accepted on top of the domains. Both empty: nobody is accepted (`403`) |
| `DEFAULT_CLIENT_ID` | `default` | The tenant every accepted Google user belongs to (letters, digits, `-`, `_`) |
| `DEV_LOGIN` | off | `1` accepts `Bearer dev-token` (`client_id "dev"`) and shows "Continue as dev user" (`devLogin: true`). Local development only; never in production |
| `TRUSTED_PROXIES` | (empty) | Comma-separated peer addresses (for example `127.0.0.1` for Caddy on the same VM) whose `X-Forwarded-For` is believed. Empty: the peer address is the client's IP |
| `DEMO_CLIENT_IDS` | (empty) | Comma-separated demo tenants: each user sees only their own jobs, parties and templates (another user's is `404`), and jobs are deleted after `DEMO_RETENTION_HOURS`. **A public demo must list its tenant here**, or strangers share one workspace (the installer refuses `ALLOWED_EMAIL_DOMAINS=*` without it) |
| `DEMO_RETENTION_HOURS` | `720` (30 days) | Demo files' lifetime (PRD 5) |
| `MAX_REQUEST_BODY_KB` | `128` | Largest JSON request body, in KB, counted while it arrives and checked before the body is parsed and before sign-in (`413 payload_too_large`). Uploads (`POST /jobs`) are capped at `limits.maxFileMb` of the public config plus 1 MB of multipart envelope (`413 file_too_large`) and a result edit (`PATCH /jobs/{id}/result`) at 10 MB; the upload limit is the one value that the core, the site's file check and the docs for Caddy and the ocr module follow |
| `MAX_CONCURRENT_UPLOADS` | `2` | Uploads (`POST /jobs`) read and stored at the same time; one more is answered `503 uploads_busy` (retryable: the site says to try again in a moment). An upload is also signed in before its body is read (no or a bad token: `401`, body unread). Each upload holds about three times the file while it is checked and stored (a 6.8 MB PDF added about 21 MB), against `MemoryMax=128M` |
| `MAX_STORED_JOBS_PER_USER` | `1000` | Jobs one user may have stored, **failed jobs included** (a failed job keeps its file: History offers it as a download). An upload that would pass it is `429 storage_limit` (not retryable: delete jobs in History), checked before the PDF is parsed and before the policy, so it costs no scan and no page hold. Retention is 30 days, so 1000 is about 33 uploads a day for a month, and the demo's 10 scans per user are far below it; it stops an upload loop, not normal use. Per user within the tenant: another user's jobs never count. Whole number, at least 1 |
| `MAX_STORED_MB_PER_USER` | `1000` | The same for stored upload bytes, MB (the original plus a locked PDF's decrypted copy). At the 10 MB file limit that is 100 maximum-size files. Jobs stored before this release count 0 bytes (the `size` column is added empty). Whole number, at least 1 |
| `MAX_MODULE_RESPONSE_MB` | `12` | Largest answer the worker reads from a module, MB, counted as it arrives; past it the job fails with `module_response_too_large`, without a retry. The largest ordinary OCR answer (20,000 blocks holding 1,000,000 Gujarati characters, and 20 pictures within 5 MB) is about 12 MB; measured on Windows, reading and decoding it takes the worker from 66 MB to 116 MB |
| `RATE_LIMIT_IP_PER_MIN` | `600` | Requests per minute per client IP, on every route, counted before sign-in or any body is read (`429 rate_limited`, retryable, `Retry-After`). High on purpose: a firm's office shares one address and the site polls job status. `0` switches it off. See Rate limiting below |
| `RATE_LIMIT_STATUS_PER_MIN` | `60` | `GET /status` per IP, in a bucket of its own: the uptime check is never counted against `RATE_LIMIT_IP_PER_MIN`. `0` = off |
| `RATE_LIMIT_USER_PER_MIN` | `300` | Requests per minute per signed-in user (tenant and user id), after the token is checked. `0` = off |
| `RATE_LIMIT_JOBS_PER_MIN` | `10` | Uploads (`POST /jobs`) per minute per user, checked after sign-in and before the body is read. `0` = off |
| `RATE_LIMIT_PASSWORD_ATTEMPTS` | `5` | Wrong passwords for a locked PDF per user and file name per 15 minutes; one IP may fail 4 times that across all files. `0` = off |
| `RETENTION_DAYS` | `30` | Every job's lifetime (PRD 10.1). The history-off grace is fixed at 7 days (`history.GRACE`) |
| `DRIVE_ENABLED` | off | `1` turns Google Drive on (`drive: true` in `/public-config`). Then the four below are required: the core and the worker refuse to start without them or with a malformed key |
| `DRIVE_CLIENT_ID` | (empty) | The Web OAuth client used for Drive (a separate client from sign-in is fine) |
| `DRIVE_CLIENT_SECRET` | (empty) | Its secret. Environment or `core.env` (chmod 600) only; never committed, never logged |
| `DRIVE_REDIRECT_URI` | (empty) | Where Google sends the browser back; must be an authorized redirect URI of that client |
| `DRIVE_TOKEN_KEY` | (empty) | Fernet key(s) that encrypt the stored refresh tokens; comma separated for rotation (the first encrypts). Never defaulted |

## Identity

The frontend sends the Google Identity Services `credential` (an ID token) as `Authorization: Bearer <id_token>`; there
is no cookie. The `caller` dependency (`jobs.py`) checks it on **every request and only then**: a job already queued or
running never looks at the token, so a token that expires mid-job does not affect the job; the next API call returns
`401 unauthorized` and the frontend signs in again (Review Focus 5).

- `verify_google_token` uses `google-auth` (`google.oauth2.id_token.verify_oauth2_token`): signature against Google's
  certificates, audience `GOOGLE_CLIENT_ID`, issuer `accounts.google.com`, expiry. `email_verified` must be true.
- **Mapping rule.** One deployment is one client's single-tenant bundle: every accepted user gets `client_id =
  DEFAULT_CLIENT_ID` and `user_id = google:<sub>` (Google's stable id). Accepted means the email is in `ALLOWED_EMAILS`
  (exact match), or its domain is in `ALLOWED_EMAIL_DOMAINS` **and** equals the token's `hd` (Workspace domain) claim, or
  the list is `*`. A personal Google account registered with a firm address has no `hd` and is refused. The public demo:
  `DEFAULT_CLIENT_ID=demo`, `ALLOWED_EMAIL_DOMAINS=*`, `DEMO_CLIENT_IDS=demo` and `policy` pointing at `policy_demo`.
- **Scope.** On a firm tenant colleagues share the tenant's jobs, parties and templates. On a tenant in `DEMO_CLIENT_IDS`
  the caller gets `Caller.owner = user_id` (set once, in `caller_from_header`) and every job, party and template read or
  delete in `Store` also filters on it, so a stranger's job is `404` on every route (list, get, file, result, PATCH,
  delete, export, compare, Drive retry). Search, settings and Drive are per user everywhere. Retention and the worker
  stay cross-tenant.
- Errors: missing, malformed, forged, expired or wrong-audience token `401 unauthorized`; valid token but unverified email
  or not accepted `403 forbidden`; Google's certificates unreachable `503 auth_unavailable` (retryable). Never a 500.
- `Bearer dev-token` works only with `DEV_LOGIN=1` (off by default). Local development: put `DEV_LOGIN=1` in `core.env`.
- Google's certificates are fetched with httpx and cached for their `max-age` (`identity.CertsTransport`; tests replace
  `app.state.google_transport`, so no test touches the network). Tokens are never logged; rejections log the exception type only.
- **Client IP** (sent to the policy as `caller.ip`): the peer address. Only when the peer is in `TRUSTED_PROXIES` is
  `X-Forwarded-For` read, taking its rightmost address that is not a trusted proxy (addresses to its left come from the
  client and can be forged).

## Rate limiting

`ratelimit.py`: `RateLimiter` is an in-process fixed-window counter (injectable clock, at most 50,000 keys: expired keys are
swept first, then the oldest dropped, so memory is bounded). Four ceilings, all `429 {code: "rate_limited", retryable: true}`
with `Retry-After` (seconds), in the order a request meets them:

1. **Per IP, every route** (`RateLimitMiddleware`, outside the body limit and inside CORS, so the 429 carries CORS headers):
   `RATE_LIMIT_IP_PER_MIN`. The IP is `identity.client_ip`, so `X-Forwarded-For` counts only when the peer is in
   `TRUSTED_PROXIES` (the rightmost hop that is not a proxy). Without `TRUSTED_PROXIES` behind Caddy every user would share
   `127.0.0.1`: the installer requires it. `GET /status` has its own bucket (`RATE_LIMIT_STATUS_PER_MIN`), so the uptime check
   never fails because the API is busy. CORS preflights are answered before this runs and are not counted.
2. **Per user, uploads** (`body_limit`, after the sign-in it already does, before the body is read): `RATE_LIMIT_JOBS_PER_MIN`.
3. **Per user, any signed-in route** (`jobs.caller`): `RATE_LIMIT_USER_PER_MIN`.
4. **Wrong passwords** (`jobs.read_pdf_guarded`): only a `password_wrong` answer counts (the first upload of a locked file has
   no password and is the normal prompt). Keys: user plus file name, and IP (4 times the per-file limit), 15 minute window.
   At the limit even the right password is refused until the window ends, which is what stops guessing.

Limits live in one process and reset when it restarts; the window is fixed, so a burst can straddle two windows. This is the
inner layer that knows users; Caddy or Cloudflare in front (connection and request ceilings, bot rules) is the outer one and
complements it. The `policy` module's scan counts (trial, per IP per day) are separate and still apply.

## Retention

`run_retention(now) -> RetentionReport` deletes jobs (file, row, results and search rows, all in `Store.delete_job`, the
one delete path) created before `now - DEMO_RETENTION_HOURS` for tenants in `DEMO_CLIENT_IDS`, before
`now - RETENTION_DAYS` for every tenant, and the history-off jobs below. Running jobs are skipped, except that a job
still `running` `retention.STUCK_RUNNING_HOURS` (24) after upload is first failed (`worker_restarted`, audited with
reason `stuck_running`) and then follows the rules above. The worker itself fails every job left `running` when it
starts (`worker.recover_running_jobs`: `failed`, `worker_restarted`, policy hold released, audited). Each deletion goes
through the tenant-scoped `Store.delete_job(client_id, job_id)` and writes an `audit` row (`client_id, job_id, event
'retention_delete', reason 'demo_expired' | 'retention_expired' | 'history_off', at`), never content. A second run
deletes nothing. A job whose file cannot be deleted is logged (id and exception type) and left whole for the next run;
the run carries on. `now` is injectable for tests (the API's clock is `app.state.clock`).

The nightly CLI needs `FILE_KEY` in the same `core.env` as the app, because it opens the encrypted `core.db`. With no key,
or a key that does not open it, it prints one line to stderr and exits 1 (no traceback, nothing created or changed).

`Store.delete_job` deletes the file first, then the row, results, pictures and search rows in one transaction, then folds the
WAL back and truncates it (`wal_checkpoint(TRUNCATE)`): `secure_delete` zeroes the freed pages, but the WAL would otherwise
keep the earlier versions, readable with the key (`tests/test_access_audit.py` decrypts the pages to check). If the file delete
fails, nothing changes; if the database step fails after it, the job stays listed without its file (download: `404`)
and the next run finishes the delete. Document content is never left behind with no job pointing at it.

### History setting

`keep_history` is per user per tenant (`user_settings` table), on by default. When a user turns it **off** at time T,
their finished jobs (`done`/`failed`) are deleted by retention once both T and the job's creation are more than 7 days
ago (`history.GRACE`): existing jobs go at T + 7 days (reported as `delete_after`), new jobs 7 days after they are
created. Turning it off again does not move T. Turning it back **on** clears T, which cancels every pending deletion
(nothing has been deleted before the grace ends). Other users and other tenants are never matched: the join is on
`(client_id, user_id)`.

Run it nightly with the same `core.env`, from `backend/`. Cron (with `flock`, so two runs never overlap):

```
15 2 * * *  cd /opt/lipiparse/backend && flock -n /tmp/lipiparse-retention.lock .venv/bin/python -m core.retention >> /var/log/lipiparse-retention.log 2>&1
```

Or a systemd timer: a `lipiparse-retention.service` (`Type=oneshot`, `WorkingDirectory=/opt/lipiparse/backend`,
`ExecStart=/usr/bin/flock -n /tmp/lipiparse-retention.lock /opt/lipiparse/backend/.venv/bin/python -m core.retention`)
plus a `lipiparse-retention.timer` with `OnCalendar=*-*-* 02:15:00` and `Persistent=true`.

## Storage

All file access goes through `storage.Storage` (`put(key, data)`, `get(key)` (`FileNotFoundError` when absent),
`delete(key)` (absent is fine), `list(prefix)`). `LocalStorage(DATA_DIR/files, FILE_KEY)` writes
`<client_id>/<job_id>.enc`: the bytes gzipped, then encrypted with AES-256-GCM under the first `FILE_KEY` key, with the
storage key as associated data (a file moved to another key does not decrypt). `get` tries each listed key. This is
encryption at rest for documents: it protects a copied or backed-up data folder, not a running server whose
`core.env` is readable. Plaintext limits: a large upload is held in a temporary file in the service's private `/tmp`
while it is received; temp files of the native OCR code have not been checked. Keys are checked strictly: `/`-separated segments of letters, digits, `_`, `-` and
inner dots only, at most 128 characters each; `..`, absolute paths, drive letters, backslashes, empty segments, NUL
and Windows device names are refused (`ValueError`), and the resolved path must stay under the root. `delete` also
removes older `.gz` and raw files.

**Files from before encryption** are not served: run `python -m core.encrypt_files` once per client (from `backend/`,
with the client's `core.env`; `deploy/install_client.sh` does it for you). It writes `.enc` beside each `.gz` or raw
file, reads it back, and removes the source only if the copy is equal. A file that fails, or that differs from an
existing `.enc`, is kept and reported as `FAILED <path>: <ErrorType>` (never contents or the key); the run goes on to
the other files and exits 1. Re-running is safe. An S3 adapter implements the same protocol and is passed as
`Store(db, files, storage=...)`; it is not built yet. (Google Drive is not a storage adapter: it is a copy saved into
the user's own Drive, below.)

## Encrypted database

`core.db` and its WAL are SQLCipher files. The key is derived from `FILE_KEY` (HMAC-SHA256 of each raw key, used as a
raw 256-bit key): the first listed key encrypts, any listed key opens, and neither `FILE_KEY` nor the derived key is ever
logged or quoted in an error. Two refusals, both a `DatabaseKeyError` (a `ValueError`) raised before anything is created or
written, so the app and the worker stop with a message and the data folder is unchanged: an **unencrypted** `core.db` is not
converted ("is not encrypted"), and a `FILE_KEY` that opens nothing ("wrong or replaced key, or the file is damaged"). On a
development machine, reset once: delete the data folder and start again.

## Google Drive

PRD 10.1 and Task 12, option A: the server saves the original and the latest result (xlsx) into a `LipiParse/` folder
in the user's own Drive, in the background, with a stored refresh token. **Real Google OAuth and Drive calls have not
been exercised**: every test uses a fake client (`app.state.drive_client`).

- **Scope** `https://www.googleapis.com/auth/drive.file` only (`drive.SCOPE`): the app sees only the files it creates.
  The folder is looked up among those and created when missing.
- **Connect** (authorization code + PKCE S256): `POST /me/drive/connect` answers `{authorize_url}` and stores a random
  single-use `state` (32 bytes) with the caller's tenant and user, the PKCE verifier and a 10-minute expiry
  (`drive_oauth_states`). The browser goes to `authorize_url` (`access_type=offline`, `prompt=consent`, so Google gives a
  refresh token); Google sends it to `DRIVE_REDIRECT_URI?code=&state=`; that page sends `POST /me/drive/callback {code,
  state}` with the caller's bearer token. The state is taken (deleted) only when it belongs to this caller, so an
  unknown, tampered, used, expired or another user's (or tenant's) state is `400 invalid_state` and Google is never
  asked. Google refusing the code: `502 drive_error`. The state is kept server-side rather than signed: unforgeable,
  single use and bound to the caller, with no signing key to manage.
- **Frontend.** The Settings page (`frontend/app/workspace/settings/page.tsx`) does the redirect and the callback: it
  navigates to `authorize_url` and, on the page at `DRIVE_REDIRECT_URI` (which must be `/workspace/settings/`), reads
  `code` and `state` from the query, sends `POST /me/drive/callback` and refetches settings; `error=access_denied` says
  the connection was cancelled. Disconnect, the History `drive_status` column and Retry match too. See
  `frontend/README.md`, "History, search, parties and settings".
- **Token at rest.** The refresh token is encrypted with Fernet (AES-128-CBC + HMAC-SHA256, from `cryptography`) under
  `DRIVE_TOKEN_KEY` and stored per tenant and user in `drive_tokens (client_id, user_id, ciphertext, needs_reconnect,
  connected_at)`. It is a credential, so it gets its own key (`DRIVE_TOKEN_KEY`), separate from `FILE_KEY`. Access
  tokens are never stored. Tokens, codes, the verifier and the client secret never appear in logs, errors, audit rows or
  responses; `DriveError` carries a short code only (`tests/test_drive.py::test_token_not_in_logs`). Every connection
  sets `PRAGMA secure_delete`, so a deleted or replaced row is zeroed in the file.
- **Key.** Generate: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
  Required when Drive is on, never defaulted; a missing or malformed key stops the core and the worker at startup with a
  message that names the variable, not the value. **Rotation:** set `DRIVE_TOKEN_KEY=<new>,<old>` and restart both: new
  tokens use the new key, old ones still decrypt. Remove the old key once every user has reconnected (ponytail: tokens
  are not re-encrypted in place; add a re-encrypt pass with `MultiFernet.rotate` if rotations become routine). A token
  no listed key can read (the key was lost or replaced) is not a crash: that save fails, the warning names
  `DRIVE_TOKEN_KEY`, and the user is asked to reconnect.
- **When a save is queued** (`jobs.drive_status = 'pending'`, `Store.queue_drive_upload`), always only for a done job
  whose owner has a working connection: when the worker finishes the job; when the owner exports and the latest
  revision is newer than the one saved (so an edited result reaches Drive, PRD question 33); and by `POST
  /jobs/{id}/drive/retry`. Another user's export never queues with the owner's token, and a job is only ever saved with
  its owner's token.
- **The save** runs in the worker process between jobs (`drive_worker.run_once`), never in a request, so it can never
  fail a job or an export. It claims one job (`uploading`, so one job is never saved twice at once; a crash leaves it
  `uploading` and the next worker start puts it back to `pending`), renders the latest revision as xlsx through the
  export module with the policy's export limits (a trial watermark applies to the Drive copy too), and saves the
  original (first time only) and the xlsx. Up to 3 attempts, pauses `backoff`, `2*backoff` (injectable `sleep`); a
  file saved in an earlier attempt is not saved again. `invalid_grant` or a 401 means the connection is dead: no
  retry, `needs_reconnect` is set, `GET /me/settings` shows `drive_connected: false, drive_reconnect_needed: true`
  until the user connects again. A failed save sets `drive_status = 'failed'` and logs a warning with the job id and a
  short code. Party sub-folders (PRD Task 13) are not built: everything goes into `LipiParse/`.
- **Disconnect** (`DELETE /me/drive`, or `POST /me/drive/disconnect`): deletes the token row, checkpoints and truncates
  the WAL (so the ciphertext is in neither `core.db` nor `core.db-wal`), then revokes the token at Google best effort
  (a failure is logged with its code only). Files in Drive stay; they are the user's. Optional body
  `{"delete_server_copies": true}` (default false) also deletes the caller's own jobs in this tenant (not running ones)
  through `Store.delete_job`, each audited (`user_delete`, reason `drive_disconnect`). Answer `{drive_connected: false,
  deleted_jobs}`.
- **Retention and history deletion never touch Drive files**: they delete the server copy only.
- **Drive off** (`DRIVE_ENABLED` unset): every Drive route is `404 not_available`, `/public-config` has `drive: false`,
  `GET /me/settings` has no `drive_connected`, nothing is queued.

## Search

SQLite FTS5 (`search_index`, tokenizer `unicode61 remove_diacritics 0` with combining marks as token characters, so
Gujarati and Hindi words stay whole). One row per result row (its cells joined with ` | `) plus one for the job name,
tagged with `client_id` and `user_id`. The worker indexes revision 1 right after saving it (a failed index is logged and
the job still finishes); an edit replaces the rows in the same transaction as the new revision (`search.index_rows`, see Result revisions); `search.reindex` rebuilds them from the latest revision. The user's `q` is split into
words, each sent as a quoted prefix term (`"rent"* "paid"*`, all must match) and bound as a parameter, so FTS syntax in
the query is never interpreted. Jobs finished before B8 are not indexed until `reindex` runs for them.

## Run

From `backend/`:

```
uvicorn --factory core.app:create_app --host 127.0.0.1 --port 8000
```

`FILE_KEY` must be set (in `core.env` or the environment), or the core refuses to start; generate one as in the table
above. Data written by an older version: `python -m core.encrypt_files` once.

With the frontend: `CORS_ORIGIN=http://localhost:3000` (the default) and point `frontend/public/config.json` `apiBase`
at `http://localhost:8000`.

## modules.yaml

```yaml
modules:                                  # name -> base URL; names are free, the kind comes from /manifest
  ocr: http://127.0.0.1:8101
  document.table: http://127.0.0.1:8102   # modules/doc_table, document type `table`
  document.bank: http://127.0.0.1:8106    # a later module
  export: http://127.0.0.1:8103           # modules/export_xlsx; the name must be `export`
  compare: http://127.0.0.1:8105          # modules/compare_ledger; the name must be `compare`; optional (the compare screen needs it)
  policy: http://127.0.0.1:8104           # modules/policy_demo; optional; absent means every action is allowed
  # policy: http://127.0.0.1:8107         # or modules/policy_plans: trial page cap, packs, annual plan (one policy per client)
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
| `POST /jobs` | Bearer | multipart `file`, `party_id?`, `template_id?` (see Templates), `password?` (used in memory, never stored: see Locked PDFs). Before the body is read: a declared size over the limit (`413 file_too_large`), the sign-in (`401`/`403`, the body stays unread) and the number of uploads being read (`503 uploads_busy`, retryable, over `MAX_CONCURRENT_UPLOADS`). Then, each before the policy so a mistake never uses up a demo scan: size (`413 file_too_large`), the user's stored jobs and bytes (`429 storage_limit`, see `MAX_STORED_JOBS_PER_USER`; failed jobs count), type (`415 unsupported_type` unless the first bytes are PDF, PNG, JPEG or TIFF, or the file is a Word `.docx` by its zip content (`word.py`, never by its name: `[Content_Types].xml` and `word/document.xml` present, declared as a plain Word document); old `.doc` / locked Word files and macro-enabled `.docm` get their own message; a `.docx` that declares more unpacked content than the OCR module reads (over 500 parts, 64 MB in all or 8 MB in one XML part: a small compressed file can hold that) is `422 too_much_text` right here, not stored and not counted. A `.docx` has no page count at upload: the OCR module estimates its pages and the worker enforces `limits.max_pages` as it does for images (a longer file then fails `page_limit`, and the page hold of `policy_plans` is released; a demo scan stays counted); the original is stored as uploaded and served as a download), `party_id` (`404 not_found` unless it is this tenant's party), `template_id` (`404 not_found` unless it is this tenant's template; `422 template_party_mismatch` when the template has a party and the job has another or none), locked PDF (`422 password_required` / `password_wrong`). Then policy `authorize` (with the file's page count when it is a readable PDF, `caller.email` and `caller.ip`): a denial returns the policy's reason as `code` (`trial_exhausted` 402, `page_limit` 422, `policy_unavailable` 503, other reasons 403). An allowed scan's `limits.max_pages` is stored on the job; the worker fails a longer file with `page_limit`. Over `limits.maxFileMb`: `413 file_too_large`. Stores the file and a `queued` job |
| `GET /parties` | Bearer | `[{id, name}]`, this tenant's parties in creation order (the frontend's `PartyPicker`) |
| `POST /parties` | Bearer | Body `{"name": "..."}`; answers `200 {id, name}`. Name rules and duplicates in Parties below; a bad body or name is `422 invalid_request` |
| `GET /jobs?party_id=` | Bearer | The caller's tenant's jobs, newest first; with `party_id` only that party's (an id of another tenant, or an unknown one, matches nothing) |
| `GET /jobs/{id}` | Bearer | `{id, status, name, party_id, created_at, edited_by_user, drive_status, error?}` (`drive_status`: `null`, `pending`, `done` or `failed`; `party_id` is `null` without a party; the party's name comes from `GET /parties`); another tenant's job is `404` |
| `DELETE /jobs/{id}` | Bearer | `204`; removes the file, row, results and search rows, writes an audit row (`user_delete`); another tenant's job is `404` |
| `GET /jobs/{id}/file` | Bearer | The original upload, byte-identical (read through the storage adapter), as an attachment. For a locked PDF this is the encrypted file as uploaded |
| `GET /me/settings` | Bearer | `{keep_history, delete_after?}` for this user in this tenant; `delete_after` (ISO time) only while history is off. With Drive on also `drive_connected` and, when the connection stopped working, `drive_reconnect_needed: true` |
| `GET /me/plan` | Bearer | What this user has used and left, for the plans screen and the profile: `{trial_pages_left?, pages_left?, annual_until?, scans_used?, scans_left?, pages_used?, max_pages_per_scan?}` for this user in this tenant, from the policy module's optional `GET /balance`. `policy_demo` answers `{scans_used, scans_left, pages_used, max_pages_per_scan}` (10 lifetime scans, 5 pages per scan); `policy_plans` answers `{trial_pages_left?, pages_left?, annual_until?}`. `{}` when there is no policy (no limits to show), it has no balance (404), it is down or refused, or it answers nonsense. Only those fields (integers are whole numbers of 0 or more), only well-formed values. Call it again after each job finishes: `scans_used` moves when an upload is accepted, `pages_used` and the page balances when the job is done or failed. The ids sent to the policy come from the token: a query string cannot ask about someone else. See Plans below |
| `PUT /me/settings` | Bearer | Body exactly `{"keep_history": true\|false}` (a JSON boolean; any other body or extra key: `422 invalid_request`). Returns the same shape as GET |
| `GET /search?q=&offset=` | Bearer | `[{job_id, job_name, row, text}]`: `row` is the 0-based result row, `null` when the job name matched; `text` is the plain row text (the frontend marks the term). Only the caller's own jobs (client_id **and** user_id). 50 hits per call, best first; `offset` 0 to 500; `q` over 200 characters or a bad `offset`: `422 invalid_request`. A `q` with no words (`*`, `"`, `(`) returns `[]` |
| `GET /jobs/{id}/result?revision=` | Bearer | `JobResult` of the latest (or the given) revision. `409 not_ready` (retryable) while `queued`/`running`, `409 job_failed` with the job's message when failed, `404` for another tenant's job or an unknown revision |
| `PATCH /jobs/{id}/result` | Bearer | Body `{"base_revision": n, "rows": [...]}` and optionally `"details": [...]`; returns the new revision's `JobResult` (`revision` n+1, `edited_by_user: true`, same `columns`, the saved `rows`, recomputed `checks`, the saved or kept `details`). Rules and errors in "Result revisions" below |
| `POST /me/drive/connect` | Bearer | `{authorize_url}` (Google Drive below). Drive off: `404 not_available` (all Drive routes) |
| `POST /me/drive/callback` | Bearer | Body `{code, state}` from the redirect; `{drive_connected: true}`. `400 invalid_state`, `502 drive_error` |
| `DELETE /me/drive`, `POST /me/drive/disconnect` | Bearer | Optional body `{delete_server_copies: bool}`; `{drive_connected: false, deleted_jobs}` |
| `POST /jobs/{id}/drive/retry` | Bearer | The job's owner only (others `404`); done jobs (`409 not_ready`); needs a working connection (`409 drive_not_connected`). Queues the save; answers the job |
| `GET /templates?party_id=` | Bearer | `[{id, name, party_id, mapping}]` in creation order: the tenant's templates of that party; without `party_id`, those saved with no party (another tenant's party id matches nothing) |
| `POST /templates` | Bearer | Body `{name, party_id, mapping}` (`party_id` may be `null`, empty or left out); answers `200` with the template. `422 invalid_request` for a bad body, `404 not_found` for a party that is not this tenant's, `409 duplicate_name` |
| `GET /templates/{id}`, `DELETE /templates/{id}` | Bearer | The template, or `204`; another tenant's or an unknown id is `404 not_found` |
| `GET /jobs/{id}/export?format=xlsx\|csv\|md` | Bearer | The latest revision as a file (`Content-Disposition: attachment; filename*=UTF-8''<job name, extension swapped>`, exposed to the browser by CORS). Another tenant's job: `404`. Not finished: `409 not_ready` (retryable); failed: `409 job_failed`. Missing or unknown `format`: `422 invalid_request`. Policy `authorize(action='export')` runs first: a denial returns its reason as `code` (like job create); its `limits.max_rows` and `limits.watermark` are passed to the module as render options. Export module not configured, down, slow or refused: `503 module_unavailable` (retryable). A module refusal (`too_many_rows`, ...) is passed on with its own code |
| `POST /compare` | Bearer | Body `{job_id_1, job_id_2}`; Audit Ledger compare of two finished jobs, see "Ledger compare" below. Answers `{matched, only_in_1, only_in_2, amount_differs, period_mismatch, warnings}`. The same job twice: `422 invalid_request`; another tenant's or an unknown id (either one): `404 not_found`; not finished `409 not_ready` (retryable), failed `409 job_failed`; no usable columns `422 unsupported_table`; policy `authorize(action='compare')` denial: its reason as `code`; module not configured, down or slow: `503 module_unavailable` (retryable); a module refusal (`too_many_rows`) is passed on as `422` |

Job status: `queued`, `running`, `done`, `failed`. The worker takes jobs with `Store.claim_next_job()`, which serves
tenants round-robin (the tenant served longest ago goes next), and ends each with `Store.finish_job()`.

## Plans

The plans screen (PRD Task 16) needs two things from the service, and the core has no plan logic of its own:

- **Prices and pack sizes** are the `plans` block of `public-config.json` (`PUBLIC_CONFIG_FILE`), served by `GET /public-config`
  as written: `{currency?, packs?: [{id, pages, price}], annual?: {price}}`. Without a `plans` key the frontend says plans are not
  available yet. No price is set by this project: they are whatever the client's files say.
- **What this user has left** is `GET /me/plan`, which asks the `policy` module's optional `GET /balance?client_id=&user_id=`
  (`contracts/policy.yaml`). `modules/policy_plans` answers the page balance; `policy_demo` answers its scan and page usage.

`policy_plans` enforces from its own plans YAML while the core publishes from `public-config.json`, so the two must say the
same. The single source is the plans YAML: `python -m modules.policy_plans.service <plans.yaml>` prints the `plans` block for
`public-config.json`, and setting `POLICY_PLANS_PUBLIC_CONFIG` on the module makes it refuse to start when the file differs.
The core does not import the module (`ci/check_layering.py`). Packs and the annual plan are granted by the operator for now
(`POST /grant` on the module, see its README); payment comes later.

## Ledger compare

`POST /compare {job_id_1, job_id_2}` (`routes_compare.py`, PRD Task 15) compares the **latest revision** of two finished jobs
of the caller's tenant (an edit made with `PATCH` is what gets compared). Checks in order: token, body, same job twice
(`422 invalid_request`), tenant (`404 not_found`, the same answer for another tenant's and an unknown id, whichever of the
two ids it is), job state (`409`), policy, columns, then the `compare` module over HTTP (`modules/compare_ledger`).

**Columns** are found by header text, case-folded, never by position (`pick_columns`):

| Role | Header words |
|---|---|
| date | `date`, `तारीख`, `दिनांक`, `તારીખ` (a `value date` column only when there is no other date column) |
| amount | `amount`, `amt`, `रकम`, `राशि`, `રકમ` |
| debit | `debit`, `withdrawal(s)`, `dr`, `डेबिट`, `नामे`, `निकासी`, `ડેબિટ`, `ઉધાર` |
| credit | `credit`, `deposit(s)`, `cr`, `क्रेडिट`, `जमा`, `ક્રેડિટ`, `જમા` |
| narration (optional) | `narration`, `particulars`, `description`, `details`, `remarks`, `विवरण`, `ब्योरा`, `વિગત`, `વર્ણન` |

A header that fits several roles takes the first of debit, credit, date, narration, amount (`Debit Amount` is a debit
column); one that fits both debit and credit (`Amount (Dr/Cr)`) is an amount column. With both a debit and a credit
column the ledger amount is credit minus debit (an `amount` column is then ignored); otherwise it is the amount column.
No date column, or no amount column and no debit-plus-credit pair: `422 unsupported_table` ("no date column was found"; it
never repeats a header). The cells go to the module as printed and it reads them (see its README); rows with no date and no
amount (an OCR line that wrapped) are dropped, other rows are kept, so a "Total" or closing-balance row shows up under
only in one ledger. A separate `Dr/Cr` marker column is not read: with such a table the amounts are unsigned.

**Period.** A ledger has a period only when a check of its result carries `period: {from, to}` (ISO dates); the generic
table module produces none, so the module judges periods only once a document module supplies them (an unreadable
period is ignored). So `period_mismatch` is `false` for today's results.

**Answer** (the shape of `frontend/app/workspace/compare/page.tsx`): `matched` and `only_in_1` / `only_in_2` hold
`{date, narration, amount}`, `amount_differs` holds `{date, narration, amount_1, amount_2}`. `date` and `narration` are the
text as printed (ledger 1's for a pair; Gujarati and Hindi come back verbatim), `amount` is the signed number
(credit positive, debit negative), or the printed text when it could not be read. `period_mismatch` is true when the module
sent a `period_mismatch` warning; `warnings` is the module's list (`period_mismatch`, `unreadable_rows`).

## Result revisions

Revision 1 is the pipeline's OCR output and is never overwritten. An edit is `PATCH /jobs/{id}/result` with exactly
`{"base_revision": <int >= 1>, "rows": [{<field>: <string | number | null>}, ...], "details"?: [{label, value, place}, ...]}`
(what `frontend/lib/results.ts` `saveEdit` sends) and answers `200` with the new revision's `JobResult`. Every earlier revision stays as it was
(`GET /jobs/{id}/result?revision=n`); `GET` without `revision`, the export and the search index always use the latest.
`edited_by_user` is true from revision 2 on, and `edited_by_user` on `GET /jobs` and `GET /jobs/{id}` is true when the
job has such a revision. The uploaded file is never touched.

- **Columns are not editable.** The new revision keeps the latest revision's `columns`. A body with a `columns` key (or
  any key other than `base_revision`, `rows` and `details`) is `422 invalid_request`.
- **Details** (the lines before and after the table). Without `details` the new revision keeps the latest revision's;
  with it they are replaced by exactly that list (`[]` removes them all), so a change to the details alone is a new
  revision too. Each item is exactly `{label, value, place}`: `label` and `value` text of at most 2,000 characters
  (a line with no value is all label), `place` `"before"` or `"after"`; at most 1,000 items, else `422 invalid_request`
  (`results.py`). Details are saved in the same transaction as the rows and go to the xlsx export; they are not in
  the search index.
- **Rows.** Each row may only use `field`s that are columns; it may leave some out (an OCR table can be ragged, and
  restoring revision 1 must work), and the document module's `ragged_row` check reports it. A cell is a string (at most
  10,000 characters), a finite number (whole numbers up to 2**53) or `null`; booleans, lists and objects are refused.
  Ceilings (`results.py`): 10,000 rows, 200,000 cells, a 10 MB body.
- **Stale edits.** `base_revision` must be the latest revision, otherwise `409 stale_revision` (retryable `false`, "Someone
  else saved a newer revision. Reload to see it."), also for a number ahead of the latest. The frontend keeps the draft and
  offers to reload or to save over the latest (it reads the latest, then sends that revision as `base_revision`).
- **Two saves at once.** The check is also the primary key `(job_id, revision)`: of two PATCHes with the same
  `base_revision` exactly one inserts revision n+1, the other gets `409 stale_revision`.
- **Checks are recomputed**, never taken from the client: the core calls the document module's `POST /validate` (the
  first pipeline's `document` step, found live) with the columns and the new rows. The module down, slow, or not
  configured: `503 module_unavailable` (retryable) and **nothing is saved**; an unreadable answer: `502 module_error`,
  nothing saved. Revision 1 keeps the checks it was saved with.
- **Atomic.** The revision and the replacement of the job's search rows are one transaction (`Store.save_result(...,
  search_rows=)`), so an edit is never saved without its index or indexed without being saved. After it, a search finds
  the edited text and no longer the replaced text. A job deleted meanwhile saves nothing (`404`).
- **Errors, in the order they are checked:** another tenant's or unknown job `404 not_found`; job not finished `409
  not_ready` (retryable), failed `409 job_failed`; bad body `422 invalid_request` (the message never repeats what was
  sent, and never a `500`); stale `409 stale_revision`; checker unavailable `503 module_unavailable`.

## Parties

A party is one client of the firm (PRD 12.1 Task 13). Table `parties (id, client_id, name, name_key, created_at)`, unique
per `(client_id, name_key)`; created with `CREATE TABLE IF NOT EXISTS`, so an older database just gains it.

- **Name.** Trimmed, inner whitespace collapsed to one space, NFC-normalized, 1 to 120 characters. Control characters
  (NUL, tab, newline, ...), line and paragraph separators and lone surrogates are refused: `422 invalid_request`. Format
  characters such as ZWJ and ZWNJ are kept (Hindi and Gujarati text uses them). Gujarati, Hindi, emoji and accents round trip.
- **Duplicates.** Unique per tenant, compared with Unicode case folding (`Straße` equals `STRASSE`). Adding a name the tenant
  already has answers `200` with the existing party instead of `409`: the frontend's "New party" form selects whatever id
  comes back, so this needs no error path. Two tenants may each have an `Acme Traders`: separate ids.
- **Jobs.** `POST /jobs` with a `party_id` that is not this tenant's party (another tenant's, unknown, malformed) is
  `404 not_found` and nothing is stored. `GET /jobs?party_id=` filters history. There is no party delete or rename yet.

## Templates

A template is a saved column mapping for one party, or for no party (PRD 12.1 Task 14). Table `templates (id, client_id,
party_id, name, name_key, mapping, created_at)`, created with `CREATE TABLE IF NOT EXISTS`; `jobs` gains `template_id`
(added by `ALTER TABLE` on an older database). `mapping` is the frontend's `{field: header}`, taken from a job's columns.

- **Name.** The party rules: trimmed, whitespace collapsed, NFC, 1 to 120 characters, no control characters. **Unique** per
  tenant and party (no party counts as its own party), compared with Unicode case folding: a second `POST` with the same
  name is `409 duplicate_name` (it never overwrites; delete the old one first). The mock core allows duplicates; the real core does not.
- **Mapping.** An object of 1 to 200 entries. A key is a column id (`[A-Za-z0-9_.-]`, up to 64; not `__proto__`,
  `constructor` or `prototype`); a value is a header text of up to 200 characters (empty allowed: an OCR column can have no
  header), NFC with whitespace collapsed, no control characters. Anything else (numbers, null, nested values, extra body
  keys, a body over 64 KB, NaN) is `422 invalid_request` and nothing is saved. Header text is stored and served as it is, so
  a formula or markup is inert here; the export module escapes formulas.
- **Party.** `party_id` must be this tenant's party (`404`), or empty. A template with a party can be used only for a job of
  that party; a template with none can be used for any job.
- **Applying.** `POST /jobs` takes an optional form field `template_id` (checked before the policy, see the table above;
  an empty field is no template) and the job records it. The worker applies the mapping to the table `/parse` returned,
  **before `/validate`**, so the checks run on the mapped table. This is revision 1; edits start from it.
  `apply_mapping` (`templates.py`): for each `field: header`, in mapping order, take the file's column with that field id;
  if there is none (or it is taken), the first free column whose header text equals `header` (NFC, whitespace collapsed, case
  folded; an empty header never matches by text). A taken column comes out named `field` with the mapping's `header`, in
  mapping order. Columns the mapping did not take **follow, in their own order, unchanged**: nothing is dropped. Cells that
  no column names stay too, so the ragged-row check still sees them.
- **Never fails a job.** A mapped column the file lacks is left out and reported as a failed check
  `template_column_missing-N` (N: its place in the mapping, so ids are unique) whose message names the header. A template
  deleted between upload and processing gives a failed check `template_unavailable`; a table the mapping cannot be applied
  to gives `template_not_applied`. These checks come first; a later `PATCH` recomputes the checks as usual.
- **Deleting** a template changes no finished job: its result keeps what was applied. There is no party delete, and
  `Store.delete_job` and retention need no change.
- **Frontend.** The templates screen lists, saves and deletes templates, and shows only when `public-config.screens` lists
  `templates`. The upload page then has an optional template picker that sends `template_id`; without the screen a
  template is applied only when `template_id` is sent directly (for example `curl -F template_id=<id> ...`). The example
  clients do not list `templates`.

## Locked PDFs

A bank PDF is often password-protected (PRD 2.2). The password is needed once, so the core opens the PDF **at upload** and
never sees the password again:

1. `POST /jobs` reads the PDF with `core/pdf_unlock.py`. Not encrypted, or encrypted with an empty user password (every
   reader opens it without asking): nothing to do, the file is stored as uploaded.
2. Encrypted, no `password` field (or an empty one): `422 password_required`, retryable `false`. Wrong password (or one over
   1,024 characters): `422 password_wrong`. Nothing is stored, no job row exists, and the policy is not asked, so a failed
   attempt does not use up a demo scan. The frontend then shows its password prompt and posts the same file again with
   `password`.
3. Right password: the job is created. **Storage rule: the original, encrypted file is stored as uploaded under
   `<client_id>/<job_id>` and is what `GET /jobs/{id}/file` returns, byte-identical; a decrypted copy is stored beside it
   under `<client_id>/<job_id>.unlocked` and `jobs.locked` is set.** The worker reads only the decrypted copy
   (`Store.read_input`); the OCR module never sees a locked file. `Store.delete_job` (user delete and retention) deletes both
   keys, so the decrypted copy never outlives its job. A locked job whose copy has gone missing fails with `file_missing`.
4. **The password is never persisted anywhere**: not in SQLite (jobs, audit), not in storage, not in logs (no line carries
   request bodies, and `PdfError` messages are fixed text), not in error responses. It lives in the request's memory until
   the response is sent. `tests/test_locked_pdf.py::test_password_not_in_db_or_logs` scans the log output, the database
   files and every stored file for it. pypdf is used in memory only; this module writes no temporary file.
5. A `password` sent with an image, with an unencrypted PDF, or with a PDF pypdf cannot read is ignored. A PDF pypdf cannot
   read at all is **not** rejected at upload (PDFium can repair files pypdf cannot): it is stored and the OCR module
   fails the job with `corrupt_file`. A locked PDF pypdf cannot read at all reaches OCR as it is and fails the job with
   the module's `password_required`.

**PDF library: pypdf 7.4.2 (BSD-3-Clause, pure Python) with `cryptography` (Apache-2.0 or BSD) for AES.** It reads RC4 (40 and
128 bit), AES-128 and AES-256, and writes a decrypted copy with no native binary to ship. `pikepdf` (MPL-2.0, wraps qpdf)
would keep the file bytes closer to the original but is a large native wheel per platform with a weak-copyleft licence;
the OCR input does not need byte fidelity, only readable pages. The decrypted copy is a pypdf rewrite of the document.

## Page limit

`page_limit` (422, retryable `false`) can come from three places, all with the same code:

- **At upload**, for a readable PDF (also a locked one, once opened): the page count is sent to the policy's `authorize`, which
  answers `page_limit` for a file over its ceiling (the demo: 5 pages). Nothing is stored and no scan is counted (the
  demo policy checks the page count before it counts a scan). The message names both numbers.
- **In the worker**, when the OCR returns more pages than the `limits.max_pages` stored on the job at upload.
- **In the OCR module** itself (`modules/ocr_liteparse`: more than 50 pages), passed on with its own code and message.

Without a policy module there is no policy ceiling at upload (`limits.maxPages` in `/public-config` is what the frontend
shows, not something the core enforces). The core has one hard ceiling of its own, `MAX_PDF_PAGES` (50, the OCR module's):
a PDF with more pages is refused `422 page_limit` while it is read at upload, before a decrypted copy is built and before
`authorize`.

Reading a PDF at upload happens before `authorize`, so it is isolated and bounded twice. First, the work (open, page count,
decrypt) runs in a short-lived child process of the core (`open_pdf_isolated`: `python -m core.pdf_unlock`, one at a time),
not in the core: it gets the file and the password on its stdin (never a command line), none of the core's environment
(no `FILE_KEY`), a wall-clock timeout (`CHILD_TIMEOUT`, 20 s) and, on Linux, a memory limit (`RLIMIT_AS`,
`CHILD_MEMORY_MB`, 768 MB: the interpreter, pypdf and `cryptography` map about 250 MB; Windows has no such limit and keeps
the other two). Only the page count and the decrypted copy come back. A child that times out, dies (memory limit, OOM
kill) or answers nothing readable is `422 pdf_too_complex` for that upload alone; the core is untouched. Second, pypdf is
held to limits that fit the core's memory (`_limits`: 16 MB per decoded stream and 10,000 array items, dictionary pairs or
page-tree entries, instead of 75 MB and 100,000). A PDF that hits one (a small file that inflates far beyond the file size
limit) is also `422 pdf_too_complex`, never a 500. The cost is about half a second of start-up per PDF upload.
The child lives in the core unit's cgroup, so it counts against `MemoryMax` with the core: `deploy/lipiparse-core@.service`
sets `OOMPolicy=continue` so a child killed for memory fails only its own upload. If uploads near the file size limit hit
`MemoryMax=128M` on the VM, raise it to `192M` (not measured on Linux).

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
`done`; then the worker sends the policy `POST /usage {caller, action: scan, pages, job_id}` (pages = the OCR page
count). A failed usage call is logged and the job stays `done`. A job that ends `failed` reports `pages: 0` the same way, so
a policy that reserved pages at `authorize` (`policy_plans`) gives them back; the policy must treat a repeated `job_id` as
one report (both policies here do). A pipeline without a `document` step fails with
`pipeline_misconfigured`. A job whose OCR returns more pages than its `max_pages` fails with `page_limit`.

- **Retries:** only errors whose body has `retryable: true` are retried: 3 attempts, pauses of `backoff`, `2*backoff`
  seconds (default 0.5). Any other error fails the job at once with the module's own `code` and `message`.
- **Module down, slow or unreadable:** the job fails (`module_unavailable`, `module_timeout`, `module_error`,
  `module_refused`) with a message naming the module. The uploaded file is never touched, so nothing is lost.
  A module that cannot be connected to is waited for (up to 120 s); a connection lost after the file was sent is retried
  once (a restart), and a second loss fails the job with `module_crashed` (the file may be what stops the module).
- **Answer size:** a module's answer is read as it arrives; past `MAX_MODULE_RESPONSE_MB` the job fails at once with
  `module_response_too_large`, without a retry.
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
DEV_LOGIN=1                       # local only: accept `dev-token`
FILE_KEY=<a key generated with the command in the config table>
# GOOGLE_CLIENT_ID=<id>.apps.googleusercontent.com   # to try real Google sign-in
# ALLOWED_EMAIL_DOMAINS=*
```

To try the demo limits, also run `policy_demo` and add `policy: http://127.0.0.1:8104` to `modules.yaml`:

```
python -m uvicorn --factory modules.policy_demo.app:create_app --host 127.0.0.1 --port 8104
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
`node scripts/serve-out.mjs --port 3000 --base /LipiParse` from `frontend/`) signs in with "Continue as dev user"
(shown only with `DEV_LOGIN=1`), which sends `dev-token`. For the compare screen also run
`python -m uvicorn --factory modules.compare_ledger.app:create_app --host 127.0.0.1 --port 8105` and add
`compare: http://127.0.0.1:8105` to `modules.yaml`.

## Test

```
python -m pytest tests/test_tenancy.py tests/test_pipeline.py tests/test_export.py tests/test_identity.py tests/test_retention.py tests/test_history_search.py tests/test_revisions.py tests/test_pdf_unlock.py tests/test_locked_pdf.py tests/test_parties.py tests/test_drive.py tests/test_templates.py tests/test_compare.py tests/test_db_encryption.py tests/test_ratelimit.py tests/test_backup_restore.py -q
```
