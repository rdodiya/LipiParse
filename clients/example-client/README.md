# EXAMPLE client bundle

Everything here is a placeholder (`example.invalid`, `REPLACE_ME`, `example-user.github.io`). No real client, domain, key or
address belongs in this repository. A client is a folder of config, not a branch of code (PRD 8.5).

## Make a real client

Copy the folder to somewhere **outside the repository** (for example `~/clients/<client-id>` on the VM), then fill it in:

```
cp -r clients/example-client ~/clients/acme && cd ~/clients/acme
cp core.env.example core.env && chmod 600 core.env     # the real file; .gitignore blocks clients/*/core.env and clients/*/secrets/
sudo sh /path/to/LipiParse/deploy/install_client.sh --dry-run ~/clients/acme
```

The folder name is the client id used by the units (`lipiparse-core@acme`), the config directory (`/etc/lipiparse/acme`)
and the data directory (`/var/lib/lipiparse/acme`): lowercase letters, digits and `-`, at most 20 characters. A real
client's name must not be committed to this public repository (PRD 8.7); keep real bundles on the VM or in a private repo.
`deploy/RUNBOOK.md` has the full install.

## Files

| File | What | Secret? |
|---|---|---|
| `core.env.example` -> `core.env` | The core's settings (below) | `core.env` stays on the VM, mode 640, never committed. It holds secrets (`FILE_KEY`, and the Drive keys when Drive is on), so treat the whole file as private |
| `secrets/` (optional) | Files for credentials added later (for example the Drive token key). Installed 600, owned by the client's service user | Yes. VM only, never committed |
| `service.env` | `CORE_PORT`: this client's core on `127.0.0.1`. Unique per client on a VM. Caddy's site block for this client proxies to it | No |
| `modules.yaml` | Which modules, their URLs and the pipeline per document type (format: `backend/core/README.md`) | No |
| `public-config.json` | Served at `GET /public-config`: `brand`, `documentTypes`, `limits` (`maxPages`, `maxFileMb`), `screens`, and optionally `trial` (`{scans, pages}`, shown on the sign-in page; only set it when a policy really enforces those numbers, as `../second-example` does for `policy_demo`). `googleClientId` here is replaced by the core's `GOOGLE_CLIENT_ID`; keep them equal | No (public) |

The systemd units set `CORE_ENV`, `MODULES_FILE`, `PUBLIC_CONFIG_FILE` and `DATA_DIR` themselves, so those paths always
match the sandbox. Do not put them in `core.env`.

## core.env

| Variable | Meaning | Installer rule |
|---|---|---|
| `CORS_ORIGIN` | The only browser origin allowed: the GitHub Pages origin (`https://<user>.github.io`, no path, no trailing slash) or the custom domain. Any other `Origin` gets `403 forbidden_origin`. Caddy does no CORS | `https://host`, not local |
| `GOOGLE_CLIENT_ID` | OAuth client id; the only accepted token audience | `<id>.apps.googleusercontent.com` |
| `ALLOWED_EMAIL_DOMAINS` / `ALLOWED_EMAILS` | Who may sign in (comma separated). A domain entry is a Google Workspace domain: the token's `hd` claim must match it. An address entry is an exact match. `*` = any Google account (public demo only). Both empty: nobody | at least one set; `*` needs `DEFAULT_CLIENT_ID` in `DEMO_CLIENT_IDS` |
| `DEFAULT_CLIENT_ID` | The tenant every accepted user belongs to. Unique per client | not `default` |
| `TRUSTED_PROXIES` | Peers whose `X-Forwarded-For` is believed: `127.0.0.1` (Caddy on the same VM) | exactly `127.0.0.1` |
| `RETENTION_DAYS` | Every job's lifetime (default 30) | whole number |
| `MAX_REQUEST_BODY_KB` | Largest JSON request body in KB (default 128), counted before the body is parsed. Uploads follow `limits.maxFileMb` in `public-config.json` instead | whole number |
| `MAX_CONCURRENT_UPLOADS`, `MAX_MODULE_RESPONSE_MB` | Uploads read at the same time (default 2; one more is told to try again) and the largest module answer the worker reads, MB (default 12) | whole number |
| `MAX_STORED_JOBS_PER_USER`, `MAX_STORED_MB_PER_USER` | Most jobs (failed ones included) and most upload MB one user may keep stored (default 1000 and 1000); past it an upload is refused until some are deleted | whole number, at least 1 |
| `DEMO_CLIENT_IDS`, `DEMO_RETENTION_HOURS` | Demo tenants: each user sees only their own jobs, parties and templates, and files go after N hours (default 720, 30 days). A public demo must list its own `DEFAULT_CLIENT_ID`; a private firm leaves it empty (colleagues share the workspace) | whole number |
| `FILE_KEY` | Encrypts every stored file (AES-256-GCM). One or more 32-byte urlsafe base64 keys (44 characters ending in `=`), comma separated: the first encrypts, all decrypt (rotation). A secret, unique per client. Lost key = lost files: keep a copy apart from the file backups. How to generate, back up and rotate it: `deploy/RUNBOOK.md`, "File encryption key" | a valid key; never printed, even when wrong |
| `DEV_LOGIN` | Accepts a fixed dev token. Local development only | refused if on |

`deploy/install_client.sh` refuses a missing value, a value containing `example`, `replace`, `changeme`, `.invalid`
or `your-`, and the unsafe values above, **before** it changes anything.

## How a second client differs

`../second-example/` is the public-demo flavour next to this private-firm one:

| | `example-client` | `second-example` |
|---|---|---|
| `DEFAULT_CLIENT_ID`, data dir, config dir | own | own |
| Google client id, `CORS_ORIGIN` | own | own |
| `CORE_PORT` | 8000 | 8010 (and its own Caddy site block and domain) |
| `document.table` in `modules.yaml` | `http://127.0.0.1:8102` (`modules/doc_table`) | `http://127.0.0.1:8106` (another build of the `document` contract) |
| `policy` | absent: no limits | `policy_demo` on 8104: free-trial limits (a paid client would use `policy_plans` on 8107 instead, with its `plans` block in `public-config.json`: `backend/modules/policy_plans/README.md`) |
| Users | named firm domain, sharing one workspace | any Google account (`*`), each scoped to their own files (`DEMO_CLIENT_IDS`), files deleted after 24 h |

Modules are processes shared by every client on the VM (one OCR process is all 1 GB can carry); the installer starts
only the shipped modules a client's `modules.yaml` points at. The core, worker and retention timer are per client.
`backend/tests/test_two_clients.py` and `deploy/test_two_clients.sh` check that both bundles load and that the registry
reports each client's own `document.table` independently.
