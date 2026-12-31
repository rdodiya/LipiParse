# Deploying LipiParse: owner's guide

For the owner. It puts the two halves live in the right order and says what the repository does not yet do. Everything is
read from the code and the workflows as they are today; where something is a gap, it says so instead of describing it.

- **Backend** (core API, worker, OCR and other modules): one small Linux VM, set up by hand with `deploy/install_client.sh`.
  Nothing deploys it automatically. `.github/workflows/backend.yml` only runs the tests.
- **Frontend** (static website and the signed-in app): built and published to GitHub Pages by
  `.github/workflows/pages.yml` on every push to `main` that touches `frontend/**` (or by hand, see 2.6). It needs
  configuration before it works against a real API.

The step-by-step VM procedure already exists in [`RUNBOOK.md`](RUNBOOK.md). This file does not copy it: it gives the order,
the decisions, every setting, and the parts the runbook does not cover. Placeholders: `<id>` client folder name,
`<api-host>` the API's domain, `<site-origin>` the website's origin (scheme and host, no path, no trailing slash),
`<repo>` the GitHub repository name.

---

## 0. Decisions

**Decided:**

| Decision | What was decided | Where it lands |
|---|---|---|
| **Website address** | Stays on GitHub Pages for now: `https://rdodiya.github.io/<repo>/` (the origin `https://rdodiya.github.io` is the default in `lib/site.ts`; change it if the repository is under another account). A **custom domain is a later, manual step** (2.4), not part of this launch. | 2.2, 2.3 |
| **Backend** | On your own server (the Linux VM of section 1). | section 1 |
| **Who may sign in** | **Anyone with a Google account** (open mode): `ALLOWED_EMAIL_DOMAINS=*` and `DEMO_CLIENT_IDS` equal to `DEFAULT_CLIENT_ID`. | `core.env` (0.1) |
| **How long files are kept** | **720 hours (30 days)** for every tenant, matching the site's "Files are kept for 30 days". `DEMO_RETENTION_HOURS` now defaults to 720 in the code, so you need not set it; setting it in `core.env` anyway keeps the value visible. | `core.env` |

**Still needed from you:**

| Item | Why it matters | Where it lands |
|---|---|---|
| **An HTTPS address for the API** (`<api-host>`) | The site is served over HTTPS, so browsers block calls to a plain `http://` API (mixed content). Caddy gets a free certificate only for a real hostname that resolves to the VM, with ports 80 and 443 open; a bare IP address will not do. You need a domain or subdomain you control (an `A` record to the VM's IP). It appears in 3 places (2.3). | DNS, `Caddyfile`, `public/config.json`, repo variable |
| **The Google OAuth client** | Created in the Google Cloud console with `https://rdodiya.github.io` as the authorized JavaScript origin (1.3). Its consent screen must be published, or only listed test users can sign in. | 1.3 |

### 0.1 What the decisions mean, exactly

`core.env` (RUNBOOK step 3 and 1.4 below; the installer refuses the bundle if the open-mode pair is not consistent):

```
CORS_ORIGIN=https://rdodiya.github.io
GOOGLE_CLIENT_ID=<number>-<hash>.apps.googleusercontent.com
ALLOWED_EMAIL_DOMAINS=*
ALLOWED_EMAILS=
DEFAULT_CLIENT_ID=<id>
DEMO_CLIENT_IDS=<id>             # the same value as DEFAULT_CLIENT_ID: each user sees only their own jobs
DEMO_RETENTION_HOURS=720
RETENTION_DAYS=30
TRUSTED_PROXIES=127.0.0.1
FILE_KEY=<44-character key from 1.5>
```

`CORS_ORIGIN` is an origin, so it has no `/<repo>` path. Leave `DEV_LOGIN` and the Drive settings unset.

Frontend (section 2):

- `frontend/public/config.json`: `{"apiBase":"https://<api-host>","contactEmail":"<address>"}`.
- Repository variable `NEXT_PUBLIC_API_ORIGIN` = `https://<api-host>` (2.1). Run the workflow after setting it (2.6).
- `pages.yml` already builds for `/<repo name>`, which is right for github.io. Nothing to change for the base path.
- `pages.yml` passes `NEXT_PUBLIC_SITE_ORIGIN` as `https://<repository owner>.github.io`, which is right for this account.
  It only has to change with the custom domain.
- Google authorized JavaScript origin: `https://rdodiya.github.io`.

Open sign-in means any Google account can create a workspace and upload documents. Add the abuse protection discussed in 4.3
(at minimum keep the `policy` free-limit module in `modules.yaml`) before you announce it. After the first deploy,
`robots.txt` does not take effect on a github.io project path (3.2); that is accepted until the custom domain.

**Other decisions, not yet made:**

| Decision | Why it matters | Where it lands |
|---|---|---|
| **Free-trial limits and prices** | A free-limit policy module (`policy_demo`: 10 scans per IP address per UTC day, 5 pages per scan) is the only thing that limits use. Leave `policy` out of `modules.yaml` and everything is unlimited. `policy_plans` (paid packs) needs two extra files you create. | `modules.yaml`, `public-config.json`, `backend/modules/policy_plans/README.md` |
| **Google Drive save** | Off by default. Turning it on needs Google's app verification for the `drive.file` scope. Leave it off for launch unless you have done that. | `core.env` (RUNBOOK, "Google Drive") |
| **Crawlers, AI crawlers, analytics** | See 3 and 4. All are decisions, and several need small code changes. | `app/robots.ts`, `lib/csp.ts` |

---

## 1. Backend, in order

Work on the VM unless it says otherwise. Do the backend **before** the website changes reach `main`: the site tells
visitors that uploaded files are encrypted, and the encryption release is what makes that true (RUNBOOK, "Release order").

### 1.1 Domain and DNS (your registrar)

Pick `<api-host>` (for example a subdomain such as `api.<your-domain>`). Create an `A` record to the VM's public IP once
you have it (1.2). Wait until `dig +short <api-host>` shows the IP before 1.8, or Caddy cannot obtain a certificate.

### 1.2 Provision the VM, get the code

RUNBOOK steps 1 and 2: Python 3.12 or newer, git 2.42 or newer (the repository uses SHA-256 object ids), Caddy, ports 80 and
443 open in the Oracle VCN security list **and** in the VM's own iptables, swap present. Then:

```
git clone https://github.com/<user>/<repo>.git ~/LipiParse && cd ~/LipiParse
```

Port 80 must stay open as well as 443: Caddy needs it to issue and renew the certificate.

### 1.3 Google sign-in client (Google Cloud console)

This must exist before `core.env` can be filled in, and it needs `<site-origin>` from section 0.

1. APIs and Services, OAuth consent screen: set it up. To let users outside your own organisation sign in, the app must be
   published (not left in "Testing", where only listed test users can sign in). Check Google's current rules for the
   consent screen; they are not in this repository.
2. Credentials, Create credentials, OAuth client ID, type **Web application**.
3. Authorized JavaScript origins: `<site-origin>` (origin only; see 2.5 for local and custom-domain extras).
4. Copy the client ID (`<number>-<hash>.apps.googleusercontent.com`). It is public, not a secret. No client secret is used
   for sign-in.

### 1.4 Create the client bundle and fill in `core.env`

RUNBOOK step 3. A bundle is a folder of config outside the repository:

```
mkdir -p ~/clients && cp -r ~/LipiParse/clients/example-client ~/clients/<id> && cd ~/clients/<id>
cp core.env.example core.env && chmod 600 core.env
```

`<id>`: lowercase letters, digits and `-`, starts with a letter, at most 20 characters. It names the services, config
folder and data folder. A real client name must not be committed to the public repository.

The bundle holds four files besides `core.env`:

| File | What to set |
|---|---|
| `service.env` | `CORE_PORT`: a free port 1024 to 65535 on loopback, unique per client on the VM. Caddy proxies to it (1.8). |
| `modules.yaml` | Which modules run and the pipeline per document type. The example is a working private-firm layout. Add the `policy:` line for free-trial limits (see `../second-example`). Format: `backend/core/README.md`. |
| `public-config.json` | Public settings the site reads from `GET /public-config`: `brand.name`, `documentTypes`, `limits.maxPages`, `limits.maxFileMb`, `screens`, and optionally `trial` (`{scans, pages}`) and `plans`. Put `trial` only if a policy really enforces those numbers. `googleClientId` here is overwritten by `GOOGLE_CLIENT_ID` below; keep them equal. |
| `core.env` | Below. |

Every `core.env` setting (full meaning: `clients/example-client/README.md` and `backend/core/README.md`). The installer
refuses placeholders (`example`, `replace`, `changeme`, `.invalid`, `your-`) before it changes anything.

| Variable | Required | How to get or choose the value |
|---|---|---|
| `CORS_ORIGIN` | yes | `<site-origin>`, from section 0. `https://host`, no path, no trailing slash. Exactly one origin is allowed; any other browser origin gets `403 forbidden_origin`. Caddy does no CORS. |
| `GOOGLE_CLIENT_ID` | yes | The client ID from 1.3. The only accepted token audience. |
| `ALLOWED_EMAIL_DOMAINS` | one of these two | Google **Workspace** domains, comma separated: the token's `hd` claim must match, so a personal Gmail account with a firm address is refused. `*` = any verified Google account (open mode; then `DEMO_CLIENT_IDS` is mandatory). |
| `ALLOWED_EMAILS` | one of these two | Exact addresses, comma separated, on top of the domains. Both empty: nobody can sign in. |
| `DEFAULT_CLIENT_ID` | yes | The tenant name: letters, digits, `-`, `_`; not `default`. Usually the same as `<id>`. |
| `TRUSTED_PROXIES` | yes | Exactly `127.0.0.1` (Caddy on the same VM). The installer refuses anything else. |
| `RETENTION_DAYS` | no, default 30 | Whole number, at least 1. Lifetime of every job. |
| `DEMO_CLIENT_IDS` | open mode: yes | Set it to the same value as `DEFAULT_CLIENT_ID`. Then each user sees only their own jobs, parties and templates. Without it, strangers would share one workspace, and the installer refuses the bundle. Leave empty for a private firm. |
| `DEMO_RETENTION_HOURS` | no, default 720 | Lifetime of files for tenants in `DEMO_CLIENT_IDS`: 720 hours is 30 days, the site's stated period. |
| `MAX_REQUEST_BODY_KB` | no, default 128 | Whole number, at least 1. The largest JSON request body in KB, counted as the bytes arrive and checked before anything is parsed or sign-in is checked (`413 payload_too_large`). It does not apply to uploads (`limits.maxFileMb`, below) or saved edits (10 MB). |
| `RATE_LIMIT_IP_PER_MIN`, `RATE_LIMIT_STATUS_PER_MIN`, `RATE_LIMIT_USER_PER_MIN`, `RATE_LIMIT_JOBS_PER_MIN`, `RATE_LIMIT_PASSWORD_ATTEMPTS` | no, defaults 600, 60, 300, 10, 5 | Request rate limits (4.3): per IP (any route; `/status` in a bucket of its own), per signed-in user, uploads per user per minute, and wrong PDF passwords per user and file name per 15 minutes. Whole numbers, `0` switches one off. The per-IP count needs `TRUSTED_PROXIES=127.0.0.1`, or every visitor shares Caddy's address. |
| `FILE_KEY` | **yes** | The encryption key, 1.5. |
| `DRIVE_ENABLED`, `DRIVE_CLIENT_ID`, `DRIVE_CLIENT_SECRET`, `DRIVE_REDIRECT_URI`, `DRIVE_TOKEN_KEY` | only for Drive | Leave all commented out unless you completed the Google side. `DRIVE_REDIRECT_URI` is `<site-origin><base path>/workspace/settings/` and must be registered on a separate Web OAuth client. `DRIVE_TOKEN_KEY` is generated with `/opt/lipiparse/venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and must be backed up like `FILE_KEY`. Details: RUNBOOK, "Google Drive". |
| `DEV_LOGIN` | never | Local development only. The installer refuses it. |

`DATA_DIR`, `CORE_ENV`, `MODULES_FILE` and `PUBLIC_CONFIG_FILE` are set by the systemd unit; do not put them in `core.env`.
`backend/core.env` in the repository checkout is for local runs only and is not used on the VM.

#### Size and processing limits

One value sets the **upload size limit**: `limits.maxFileMb` in the client's `public-config.json` (whole number of MB, default 10;
the core refuses a start with anything else). The core refuses a larger upload (`413 file_too_large`), counting the bytes as
they arrive, and the site reads the same value from `GET /public-config` and refuses a larger file before it sends it. Two
places cannot read it and must be kept above it by hand when you raise it: Caddy's `request_body max_size` in
`deploy/Caddyfile` (`maxFileMb` plus 2, at most 1MB above `OCR_MAX_FILE_MB`) and `OCR_MAX_FILE_MB` of the OCR module (default
20). Memory is the real ceiling: the core and the worker hold a whole upload in memory (128M units), so raise `MemoryMax` of
`deploy/lipiparse-core@.service` and `deploy/lipiparse-worker@.service` before raising `maxFileMb` much above 10.

The other limits are environment settings with the defaults below. A file over one of them fails with a plain message on the
job (never an engine or algorithm name). The defaults are sized for the memory caps in `deploy/modules/*.conf` and do not
reject ordinary bank statements (many-page PDFs, phone photos, 300 to 500 dpi scans).

| Setting | Where | Default | What it limits |
|---|---|---|---|
| `limits.maxFileMb` | `public-config.json` | 10 | Upload size, MB. Core (`file_too_large`), the site's file check, Caddy and `OCR_MAX_FILE_MB` follow it |
| `MAX_REQUEST_BODY_KB` | `core.env` | 128 | Largest JSON request body, KB, before it is parsed or sign-in is checked (`payload_too_large`). Caddy's `@small` block in `deploy/Caddyfile` should not be lower |
| `MAX_CONCURRENT_UPLOADS` | `core.env` | 2 | Uploads read and stored at the same time (`503 uploads_busy`, retryable; the site asks to try again). Each holds about three times the file. An upload without a valid sign-in is refused before its body is read |
| `RATE_LIMIT_*` | `core.env` | see 1.4 | Requests per minute per IP and per user, uploads per user per minute, wrong PDF passwords (`429 rate_limited`, retryable, `Retry-After`). In-process: reset by a restart, one process only |
| `MAX_STORED_JOBS_PER_USER`, `MAX_STORED_MB_PER_USER` | `core.env` | 1000, 1000 | Jobs and upload MB one user may keep stored, failed jobs included (`429 storage_limit`, not retryable: the user deletes jobs in History). Stops an upload loop from filling the disk; size the data disk for users times 1 GB in the worst case, or lower them |
| `MAX_MODULE_RESPONSE_MB` | `core.env` | 12 | Largest module answer the worker reads, MB (`module_response_too_large`, not retried). The largest ordinary OCR answer is about 12 MB |
| `OCR_MAX_FILE_MB` | `deploy/modules/ocr_liteparse.conf` | 20 | Largest file the OCR module reads. Must stay above `limits.maxFileMb` |
| `OCR_MAX_PAGE_PIXELS` | `deploy/modules/ocr_liteparse.conf` | 24,000,000 | Pixels of one rendered page or decoded image. A larger PDF page is read at a lower resolution, a larger image is refused (`page_too_large`). 24 megapixels is a 500 dpi A4 scan |
| `OCR_MAX_IMAGE_PIXELS` | `deploy/modules/ocr_liteparse.conf` | 40,000,000 | Pixels of the pictures drawn in one PDF. Over it the pictures are left out and the text is still read |
| `OCR_MAX_PAGE_PICTURE_MB` | `deploy/modules/ocr_liteparse.conf` | 80 | Decoded MB, on one page, of the pictures the reader holds whole (inline pictures, masks, JBIG2), counted before the file is opened (`page_too_large`). A 500 dpi A4 colour scan is 73 MB |
| `OCR_MAX_TEXT_ITEMS` | `deploy/modules/ocr_liteparse.conf` | 20,000 | Text runs in one document, and blocks returned (`too_much_text`) |
| `OCR_MAX_TEXT_CHARS` | `deploy/modules/ocr_liteparse.conf` | 1,000,000 | Characters of text in one document (`too_much_text`) |
| `DOC_TABLE_MAX_BODY_MB` | `deploy/modules/doc_table.conf` | 12 | Largest request to the table module, MB, counted as it arrives (`413`). The largest ordinary one is about 10 MB (a saved edit) |
| `DOC_TABLE_MAX_BLOCKS` | `deploy/modules/doc_table.conf` | 20,000 | Text blocks the table module accepts, counted before the request is decoded (`too_many_blocks`) |
| `DOC_TABLE_MAX_COLUMNS` | `deploy/modules/doc_table.conf` | 50 | Columns of the table found (`table_too_wide`) |
| `DOC_TABLE_MAX_CELLS` | `deploy/modules/doc_table.conf` | 200,000 | Rows x columns of the table found (`table_too_large`) |

Module settings go in the module's drop-in (`Environment=` lines) and take effect after
`sudo systemctl restart lipiparse-module@<module>`.

The worker sends a file to a module at most twice when the connection is lost after the file went out (a restart is
survived once); a second loss fails the job with `module_crashed` instead of waiting two minutes and resending again. A module
that cannot be connected to is still waited for, up to two minutes.

### 1.5 Generate and back up the encryption key

The key encrypts every stored file and the database. Generate one per client, on the VM:

```
python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Paste it as `FILE_KEY=<key>` in `core.env` (44 characters, ends in `=`). **Lost key means lost accounts, history, data and
files, with no recovery.** Before you go on, store a copy in a password manager or vault that is not part of any server
backup; a backup that holds both the data and the key protects nothing. Never paste it into chat or tickets. Rotation and
the installer's file conversion: RUNBOOK, "File encryption key". The `sqlite3` command-line tool cannot open `core.db`.

### 1.6 Dry run, install, OCR language data

```
cd ~/LipiParse && sudo sh deploy/install_client.sh --dry-run ~/clients/<id>    # validates, changes nothing
sudo sh deploy/install_client.sh ~/clients/<id>
```

RUNBOOK steps 4 and 5. Expect one warning: the OCR module will not start until its language files exist. RUNBOOK step 6
seeds `eng`, `hin` and `guj` (checksums are given there). Documents in English, Hindi and Gujarati are what is supported
today. Another language needs its `.traineddata` file **and a code change**: the module's language list
(`LANGUAGES` in `backend/modules/ocr_liteparse/service.py`) is fixed to those three and rejects any other hint.

### 1.7 TLS: Caddy

RUNBOOK step 7. In `deploy/Caddyfile` replace `api.example.invalid` with `<api-host>`, the placeholder ACME email with
yours, and `127.0.0.1:8000` with the client's `CORE_PORT`. Keep `max_size` above `limits.maxFileMb` and at most 1MB above `OCR_MAX_FILE_MB` (see "Size and processing limits" in 1.4); the second `request_body` block caps every other request at 128KB. Then:

```
sudo cp deploy/Caddyfile /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo mkdir -p /var/log/caddy && sudo chown caddy:caddy /var/log/caddy
sudo systemctl reload caddy
```

The Caddyfile had never been run through `caddy validate` when this guide was written (RUNBOOK, "What has NOT been verified"); the alpha VM's Caddyfile passed it on 29 and 30 December 2026 (`docs/jan-release-and-firm-roadmap.md`). Fix whatever it reports.
Certificates are automatic and renew themselves.

### 1.8 Verify the backend

RUNBOOK step 8, then:

```
curl -s http://127.0.0.1:<CORE_PORT>/status                         # on the VM: core ok, every module "status":"ok"
curl -si https://<api-host>/public-config                           # 200, valid certificate, your brand and limits
curl -si https://<api-host>/public-config -H 'Origin: https://evil.example'   # 403 forbidden_origin
curl -si https://<api-host>/jobs                                    # 401 unauthorized
```

The full checklist, which needs the deployed site, is RUNBOOK step 11. Run it after section 2.

### 1.9 Backups

What the repository gives you (full description: RUNBOOK, "Backups and restore"): `deploy/backup_client.sh`, run nightly at
03:30 by `lipiparse-backup@<id>.timer` (the installer installs and enables it), and `deploy/restore_client.sh`. A backup is one
archive per client in `/var/backups/lipiparse/<id>/`: a consistent copy of `core.db` (SQLite online backup, the core keeps
running), the stored files, the policy databases and the non-secret config, encrypted with a passphrase and checksummed, kept
14 days (`BACKUP_KEEP_DAYS`). **The scripts and the database helper are tested end to end on a real encrypted database
(`backend/tests/test_backup_restore.py`); the units, `runuser` and a restore on a second VM have not been run.**

Your part, once:

1. Create the passphrase file and copy it into your password manager: `sudo sh -c 'umask 077; head -c 32 /dev/urandom | base64 > /etc/lipiparse/backup.pass'`.
   Until it exists the nightly run fails loudly (`systemctl --failed`).
2. Keep **`FILE_KEY`** (and **`DRIVE_TOKEN_KEY`** if Drive is on) in the password manager too, in a different place from the
   archives. **They are deliberately not in the archive.** A backup without the `FILE_KEY` list that was in use is unreadable
   (the database and every file are encrypted under it); a backup with the key beside it protects nothing.
3. Copy the archives (with their `.sha256`) off the VM: manual, not built (rsync or rclone example in the RUNBOOK; no credentials
   are in the repository). Choose the off-VM retention to match the privacy page: a restored backup holds jobs deleted since (see E.5).
4. Start one by hand, then rehearse a restore on a spare VM or client id before real users arrive:
   `sudo systemctl start lipiparse-backup@<id>`, then `deploy/restore_client.sh --stage-only`.

Also optional: an Oracle boot-volume backup as a second layer. Snapshots taken before encryption hold files in the clear
(RUNBOOK, "Earlier copies stay plaintext"). Restore needs the same `FILE_KEY` list that encrypted the database.

Results saved by this version cannot be read by an older version, so a rollback to the old code loses access to them. Pictures kept with a result (up to 5 MB per job) grow the database and its backups.

### 1.10 Updating the backend later

```
cd ~/LipiParse && git pull && sudo sh deploy/install_client.sh ~/clients/<id>
```

Safe to repeat. It stops that client's services while it runs (a short outage), and the code is shared by every client on
the VM, so re-run the installer for each client (RUNBOOK, step 5 and the encryption notes).

---

## 2. Frontend configuration

The site is a static export. It is built once and works for any client: the only build-time inputs are the variables
below; everything per-client comes from `<api-host>/public-config` at runtime. **No repository secret is needed.** There are
no secrets in the frontend, and `npm run check:out` fails the build if `client_secret`, a private key header or
certain internal names appear in the output.

### 2.1 Every input the workflow reads

| Name | Kind | Set where | What it does |
|---|---|---|---|
| `NEXT_PUBLIC_API_ORIGIN` | **repository variable** (not a secret) | GitHub, Settings, Secrets and variables, Actions, tab **Variables**, New repository variable. Value `https://<api-host>`, scheme and host only. | Baked into the site's Content-Security-Policy `connect-src`. Unset, it defaults to `http://localhost:8000` and the production site cannot reach your API. |
| `apiBase` | committed file `frontend/public/config.json` | Edit and commit: `{"apiBase":"https://<api-host>","contactEmail":"<address>"}` | The URL the browser calls. Must have the same origin as `NEXT_PUBLIC_API_ORIGIN`; `check:out` fails the build otherwise. |
| `contactEmail` | same file | same | The address the landing page's contact form opens a `mailto:` to. The file is public, so this address is public. Empty means the form says enquiries are not set up. |
| `NEXT_PUBLIC_BASE_PATH` | set **inside the workflow** | `pages.yml`, build and e2e steps | Hard-coded to `/<repo name>`. Correct for `https://<user>.github.io/<repo>/`. For a custom domain it must become empty (2.4). |
| `NEXT_PUBLIC_SITE_ORIGIN` | read by `lib/site.ts`, set in the `pages.yml` build step | `https://${{ github.repository_owner }}.github.io` today; a literal (or a repository variable) for a custom domain | Origin used for canonical links, the absolute `og:image` URL, `sitemap.xml` and the `Sitemap:` line in `robots.txt`. Unset, it defaults to the origin written in `lib/site.ts`. |

Note the trap in the build: with the variable unset and `config.json` still on `localhost`, the build **passes**
`check:out` (both say localhost) and deploys a site that cannot reach your API. After the first deploy, check 2.7.

### 2.2 One-time GitHub settings

1. The repository must be public. The workflow clones it with plain `git clone https://github.com/<owner>/<repo>.git`
   with no credentials (a SHA-256 repository cannot use `actions/checkout`), so a private repository fails at that step.
2. Settings, Pages, Source: **GitHub Actions**.
3. Add the variable from 2.1.
4. Edit and commit `frontend/public/config.json` as in 2.1. Local development reads the same file, so afterwards keep a
   `localhost` copy for local work and do not commit it (RUNBOOK, step 10).

### 2.3 The same address in several places

If one of these disagrees, something breaks. The API domain:

| Place | Value |
|---|---|
| DNS and `deploy/Caddyfile` site block | `<api-host>` |
| `frontend/public/config.json` `apiBase` | `https://<api-host>` |
| Repository variable `NEXT_PUBLIC_API_ORIGIN` | `https://<api-host>` |

The website origin:

| Place | Value |
|---|---|
| `core.env` `CORS_ORIGIN` | `<site-origin>` |
| Google OAuth client, authorized JavaScript origins | `<site-origin>` |
| `NEXT_PUBLIC_SITE_ORIGIN` (build) | `<site-origin>` |
| `DRIVE_REDIRECT_URI`, if Drive is on | `<site-origin><base path>/workspace/settings/` |

### 2.4 Custom domain (later, manual; not part of this launch)

The site stays on github.io for now. When you add a domain, do all of this together, then redeploy (2.6):

1. Repository Settings, Pages, Custom domain: enter it, enable Enforce HTTPS. At your DNS provider create the record GitHub
   tells you to (a `CNAME` for a subdomain, to `<user>.github.io`).
2. In `pages.yml` change `NEXT_PUBLIC_BASE_PATH: /${{ github.event.repository.name }}` to an empty value in **both** the
   `build` and the `e2e` job, and set `NEXT_PUBLIC_SITE_ORIGIN` to the custom origin.
3. Update `CORS_ORIGIN`, the Google authorized origin and, if used, `DRIVE_REDIRECT_URI` to the new origin, then restart the
   core: `sudo systemctl restart lipiparse-core@<id>`.

The workflow does not do step 2 for you; today it always builds for `/<repo>`.

### 2.5 Google sign-in origins and CORS

- Google: the sign-in button runs in the browser at `<site-origin>`; that exact origin (scheme, host, port, no path) must be an
  authorized JavaScript origin on the OAuth client from 1.3. For local testing against a real client also add
  `http://localhost:3000` there and use a separate `core.env` (the production core must never allow it).
- CORS: enforced by the core, not Caddy. `CORS_ORIGIN` is the single allowed browser origin. A request with no `Origin`
  header (curl, scripts) is not rejected by CORS; it still needs a bearer token for everything except `/public-config` and
  `/status`. CORS therefore stops other websites from using your users' browsers. It is not protection against bots (4.3).
- The site's CSP (`lib/csp.ts`, a `<meta>` tag because Pages cannot send headers) allows only the site itself, your API origin
  and Google sign-in. Anything else a page loads is blocked; see 3.6.

### 2.6 Redeploy

- Push to `main` with a change under `frontend/**` (or to `pages.yml`), **or**
- GitHub, Actions, "Deploy frontend to GitHub Pages", Run workflow (it has `workflow_dispatch`).

Changing a repository variable does not redeploy by itself; run the workflow after changing it. Jobs: `build` (npm ci,
`npm test`, build, `check:out`), `deploy` (needs `build`), `e2e` (browser tests; deliberately not required for `deploy`, so a
red `e2e` still publishes). Pushes that touch only `backend/` or `deploy/` do not trigger a frontend build.

### 2.7 Verify the deployed site

- Open it: no CSP or CORS error in the browser console.
- `https://<site-origin><base path>/config.json` shows your `apiBase`, not `localhost`.
- Sign-in works for an allowed account and is refused for a disallowed one; then RUNBOOK step 11 in full.

---

## 3. After the site is live: search engines and previews

### 3.1 How pages and the sitemap are produced

- Public pages are the landing page (`app/page.tsx`), the sign-in page, and one page per markdown file under
  `frontend/content/` (`content/how-to/x.md` becomes `/how-to/x/`). Front matter `title` and `description` are required; a
  missing one fails the build. Adding or removing a markdown file adds or removes the page, the sitemap entry and the
  canonical link automatically. Links are written with a trailing slash.
- `app/sitemap.ts` lists `/` plus every content page, nothing else (no sign-in, no workspace). Entries carry `loc` only: no
  `lastmod`, no priority.
- Hard-coded link lists do **not** follow the content folder: `PUBLIC_NAV` in `lib/site.ts`, `FOOT_LINKS` in
  `app/layout.tsx` and `RELATED` in `app/[...slug]/page.tsx`. If a page is renamed or removed, edit those too. GitHub Pages
  cannot do server-side redirects and the repository has no redirect mechanism, so a removed URL becomes the 404 page.
- `npm run check:out` still requires `privacy/index.html` (with its encryption and 30-day wording) and `terms/index.html`, at
  least one `convert/*/index.html` with a title, description and canonical, a sitemap that lists the privacy and terms pages,
  and a `robots.txt` with a `Sitemap:` line. Removing the last convert page, or the privacy or terms page, fails the build.
  `FOOT_LINKS` and `RELATED` also link the terms page.

### 3.2 robots.txt and the sitemap file: the project-path problem

`app/robots.ts` and `app/sitemap.ts` are generated at build time with the base path in front of every URL. On
`https://<user>.github.io/<repo>/` the files end up at `/<repo>/robots.txt` and `/<repo>/sitemap.xml`. **Crawlers only read
`robots.txt` at the root of a host** (`https://<user>.github.io/robots.txt`), which belongs to the `<user>.github.io`
account, not to this repository. So on a project path the crawl rules do not apply at all. This is why a custom domain
(2.4), where the site is at the root, is worth adding later. The sitemap itself can still be submitted by URL (3.4).

### 3.3 Canonical URLs

Every page sets `rel=canonical` to `<site-origin><base path>/<path>/` from `NEXT_PUBLIC_SITE_ORIGIN`. If that variable is
wrong, canonicals and the sitemap point at the wrong host and search engines will prefer that one. Check after deploy:

```
curl -s <site-origin><base path>/robots.txt
curl -s <site-origin><base path>/sitemap.xml
curl -s <site-origin><base path>/privacy/ | grep -o '<link rel="canonical"[^>]*>'
```

### 3.4 Search Console and Bing

Do this by hand; the repository has no verification mechanism.

1. Google Search Console: add the site. A custom domain can be a Domain property (DNS TXT record). A project path
   (`github.io/<repo>/`) can only be a URL-prefix property.
2. Verification options for a URL-prefix property are an HTML file or an HTML meta tag. The repository has neither: for the
   file, place Google's file in `frontend/public/` (served as-is); for the tag, add `verification` to the `metadata` in
   `app/layout.tsx`. Redeploy after either.
3. Sitemaps: submit `<site-origin><base path>/sitemap.xml`. Then request indexing of the landing page.
4. Optionally repeat in Bing Webmaster Tools (it can import from Search Console).

### 3.5 Metadata, social preview, structured data

Present in code: a title (template `%s | LipiParse`), a description, canonical, and Open Graph `type`, `title`,
`description`, `url`, `siteName`, `image` (an absolute URL to `og.png`, 1200x630) with Twitter/X `summary_large_image` tags, on
the landing page and every content page. A favicon (`icon.svg`, `icon-32.png`) and an apple touch icon, in `frontend/public/`.
Sign-in, the workspace and the 404 page have their own titles and descriptions. `<html lang="en">`.

Not present (each is a gap, see section 5): **structured data** (no JSON-LD of any kind), `hreflang` or non-English pages (the
Gujarati and Hindi support is for uploaded documents, the site itself is English only), a web app manifest.

### 3.6 Analytics

None exists: no analytics script and no cookies, and the privacy page says so. Because the CSP allows scripts only from the site
and Google sign-in, any analytics service will be blocked until its origin is added in `lib/csp.ts` (and the service's own
connect and script hosts for it). Decide before adding one; the privacy page ("Cookies, tracking and fonts", "Other companies")
would need updating first.

---

## 4. Bots and abuse

### 4.1 What `robots.txt` says today

`app/robots.ts` emits a single rule group for all crawlers: allow `/`, disallow `<base path>/workspace/` and
`<base path>/login/`, plus the `Sitemap:` line. There are **no rules for AI crawlers**: whatever you want must be added.
Decide whether to allow or block training and answer-engine crawlers, and add a `rules` array to `app/robots.ts`, one entry
per user agent. Common tokens (verify each operator's current documentation): `GPTBot`, `OAI-SearchBot`, `ClaudeBot`,
`Claude-SearchBot`, `Google-Extended`, `Applebot-Extended`, `PerplexityBot`, `CCBot`. `robots.txt` is a request, not
enforcement: misbehaving crawlers ignore it, and GitHub Pages offers no way to block by user agent. Real blocking needs a
proxy or CDN in front of the site, which the repository does not include. And see 3.2: none of this takes effect on a
project path.

### 4.2 Keeping the signed-in app out of search results

What exists: the sign-in page and everything under `/workspace/` carry `<meta name="robots" content="noindex, nofollow">`
(`app/login/layout.tsx`, `app/workspace/layout.tsx`; `check:out` requires it), are left out of the sitemap, are disallowed in
`robots.txt`, and the workspace shows nothing without a token (the pages are empty shells; data comes from the API). On a
project path `robots.txt` is ignored, so `noindex` is what does the work there. A crawler only sees `noindex` if it may fetch
the page, so on the custom domain consider removing the two `Disallow` lines in `app/robots.ts` (and the matching assertion in
`tests/seo.test.tsx`). The API itself serves JSON only, behind `Content-Security-Policy: default-src 'none'`; adding
`X-Robots-Tag "noindex"` to its Caddy `header` block would keep it out of indexes.

### 4.3 What protects the API today

| Protection | Where | Limits |
|---|---|---|
| Google ID token on every request except `/public-config` and `/status`; allowlist (`ALLOWED_EMAIL_DOMAINS`, `ALLOWED_EMAILS`) | core | In open mode (`*`) any Google account can sign in |
| One allowed browser origin (CORS) | core | Browsers only. A script without an `Origin` header is not stopped by it |
| Request rate limits: per IP (every route; `/status` has its own bucket), per signed-in user, uploads per user per minute, wrong locked-PDF passwords per user and file name and per IP (`RATE_LIMIT_*`, 1.4) | core (`core/ratelimit.py`) | One process, fixed window, forgotten on restart. Per IP needs `TRUSTED_PROXIES`. A Cloudflare or other CDN in front would complement it (coarse connection and bot rules, shared across restarts); behind one, `TRUSTED_PROXIES` must list the CDN's peer address too or every user shares it. Stock Caddy has no rate limiter |
| Upload ceiling: Caddy `request_body max_size` and the core's `maxFileMb` (413); small JSON ceiling `MAX_REQUEST_BODY_KB` on every other route, counted before parsing and sign-in | Caddy, core | Size only, not request count |
| Page ceiling (`maxPages`), per-user and per-IP scan limits | `policy_demo` module (10 scans per IP per UTC day, 5 pages per scan) | Only when `policy` is in `modules.yaml`; counts scans, not requests; `policy_plans` is the paid variant |
| Per-user data scoping in open mode | `DEMO_CLIENT_IDS` | Isolation, not rate control |
| Real client IP not forgeable through `X-Forwarded-For` | Caddy plus `TRUSTED_PROXIES=127.0.0.1` | Correct only while Caddy is the sole proxy |
| Core on loopback only, API docs off (`docs_url=None`), systemd sandbox and memory caps, access log without query strings or credentials | VM units, Caddy | Memory caps contain damage; they do not refuse traffic |
| Single OCR worker, one job at a time | worker | A queue, not a limit: I found no cap on queued jobs per user outside the policy module |

**Missing, and not built:** rate limiting in Caddy (stock Caddy has no rate-limit module; it needs a third-party build) and a
limit shared across processes or restarts (the core's limits are in-process); a separate, tighter limit on failed sign-ins
(they count only in the per-IP ceiling); fail2ban or similar for
the VM's SSH and web logs; a CDN or web application firewall in front of the API; CAPTCHA on sign-in; any alert on error
rate, disk, memory or an expired certificate; an uptime check. The contact form is a `mailto:` link and has no server-side
endpoint to abuse. A public, open-to-everyone launch should at least decide on a CDN or rate limiter, and keep `policy_demo`
in place.

---

## 5. What the repository does NOT yet provide

Collected from the sections above, so nothing is assumed:

1. No automated backend deployment; the VM, DNS and Caddy steps are manual. The installer, units and Caddyfile had never
   been run on a real VM when this was written (RUNBOOK, "What has NOT been verified"); `install_client.sh` was run once on an Oracle VM on 29 and 30 December 2026 (alpha; see `docs/jan-release-and-firm-roadmap.md`), and the public cutover is still open. Google sign-in has not been exercised end to end.
2. Backups are scripted and scheduled (1.9) but never run on a VM, with no restore rehearsal yet; the off-VM copy is manual; no key
   escrow beyond your own vault.
3. `pages.yml` hard-codes the project base path and derives `NEXT_PUBLIC_SITE_ORIGIN` from the repository owner; a custom domain
   needs a workflow edit. A deploy with defaults succeeds but points at `localhost` until `config.json` is changed.
4. `robots.txt` and the sitemap are served under the project path on `github.io`, where crawlers ignore robots.txt.
5. No AI-crawler rules, no search-engine verification file or tag.
6. No structured data, manifest or `hreflang`. No analytics (by choice; the privacy page says so).
7. Rate limiting is in the core only (in-process, 4.3); no WAF, CDN, fail2ban, monitoring or alerting.
8. No redirect mechanism for renamed or removed pages; navigation lists are hard-coded in three files (3.1).
9. OCR languages beyond English, Hindi and Gujarati need a code change as well as data files (1.6).
10. The terms and privacy pages are drafts written from the code, with no company name, address or governing law. Not reviewed
    by a lawyer or for any jurisdiction (7, E).

---

## 6. Order of work, short

1. Decisions are in section 0. Still to do: an HTTPS hostname for the API (domain or subdomain, DNS ready).
2. VM, code, Google client (1.2, 1.3), bundle and `core.env` (1.4), key generated and stored in the vault (1.5).
3. Dry run, install, OCR data, Caddy (1.6, 1.7), checks (1.8).
4. GitHub: Pages source, variable, `config.json` (2.2, 2.3). Merge to `main`. The custom domain and its workflow edits (2.4) come later.
5. Run RUNBOOK step 11 against the live site. Then Search Console and the checks in 3.3 and 3.4.
6. Backups (1.9) and a test restore, before real users arrive.

---

## 7. Launch checklist (only what is done at or after deployment)

Found by checking the built site and the code against a launch list. The site at `https://rdodiya.github.io/<repo>/` is already
published by the workflow, but its `config.json` still says `localhost`, so it cannot reach any API yet. The code and content gaps
the audit found are closed in the repository: a terms page and a rewritten privacy page (drafts, see E), a favicon, an apple
touch icon and a social preview image, fonts served by the site itself (no request to Google Fonts), `noindex` on sign-in and the
workspace, titles and descriptions for sign-in, workspace and 404, and no analytics (stated on the privacy page). What is left is
what needs a deployment step or a decision, below. Placeholders as in the rest of this file.

**A. Before you tell anyone (in this order)**

1. API on HTTPS: DNS `A` record for `<api-host>`, Caddy block with that host (1.7). Check on your own machine:
   `curl -sI http://<api-host>/public-config` answers a redirect to `https://`; `curl -sI https://<api-host>/public-config`
   shows `strict-transport-security` and a valid certificate. (Caddy redirects port 80 itself; the Caddyfile has never been run, 1.7.)
2. `frontend/public/config.json`: `{"apiBase":"https://<api-host>","contactEmail":"<role address>"}`. Use an address you are
   happy to publish: the file is public and the built site shows it. Today it holds a personal address.
3. Repository variable `NEXT_PUBLIC_API_ORIGIN` = `https://<api-host>`; then run the workflow (2.6). `check:out` accepts
   `localhost` and `http://`, so it will not catch a forgotten step 2 or 3: read the live file.
   `curl -s <site-origin><base path>/config.json`
4. Google Cloud console: authorized JavaScript origin `<site-origin>` (1.3), consent screen **In production** (otherwise only
   test users sign in). Put the site's privacy page (`<site-origin><base path>/privacy/`) and terms page (`.../terms/`) on the
   consent screen. Google's rules for
   the consent screen's home-page and privacy links, and whether a `github.io` project path is accepted there, are not in this
   repository: check them in the console. A custom domain removes that doubt.
5. Open sign-in abuse limits: the example bundle has **no `policy` module**, so open mode would be unlimited. Add the `policy:` line
   to `modules.yaml` (`../second-example`). `policy_demo` allows 10 lifetime scans per user, 10 scans per IP address per UTC day
   and 5 pages per scan (the table in section 0 omits the per-user limit). The core limits request rate itself (`RATE_LIMIT_*`, 4.3):
   consider a CDN in front of `<api-host>` before announcing widely, and install fail2ban on the VM.
6. Monitoring: an outside uptime check on `https://<api-host>/status` (needs no sign-in) with an e-mail alert; one on the site.
7. Backups: the passphrase file, a first run, the off-VM copy and a test restore (1.9).

**B. Right after the deploy (about 10 minutes)**

```
curl -sI http://<site-host><base path>/ | head -3                         # 301 to https (GitHub does this)
curl -sI https://<site-host><base path>/ | grep -i strict-transport       # present (GitHub sets it)
curl -s -o /dev/null -w '%{http_code}\n' https://<site-host><base path>/no-such-page/   # 404, and the page shows "Page not found"
curl -s <site-origin><base path>/sitemap.xml | head                        # every <loc> starts with <site-origin><base path>
curl -s <site-origin><base path>/privacy/ | grep -o '<link rel="canonical"[^>]*>'
curl -s <site-origin><base path>/terms/ | grep -o '<title>[^<]*</title>'                    # Terms | LipiParse
curl -s <site-origin><base path>/ | grep -oE '<(meta property="og:image"|link rel="(icon|apple-touch-icon)")[^>]*>'   # absolute og:image; icon hrefs under <base path>
curl -sI <site-origin><base path>/og.png | head -1                                          # 200, and the same for /icon.svg, /icon-32.png, /apple-touch-icon.png
curl -s <site-origin><base path>/login/ | grep -o '<meta name="robots"[^>]*>'              # noindex, nofollow (same for /workspace/)
curl -s <site-origin><base path>/ | grep -c 'fonts.g'                                       # 0: nothing is fetched from Google Fonts
curl -si https://<api-host>/public-config -H 'Origin: https://evil.example' | head -1   # 403
```

Then in a browser: no console errors, and in the Network tab no request to `fonts.googleapis.com` or `fonts.gstatic.com` (the
only outside host is `accounts.google.com`, on the sign-in page). Sign in with a Google account that is not yours, upload a
file, delete it from History. Run a Lighthouse pass (Chrome DevTools, mobile) on `/` and `/login/` and keep the scores as the baseline.

**C. Search engines and previews (after the first good deploy)**

1. Search Console (3.4): add the property, submit `<site-origin><base path>/sitemap.xml` (it lists the public pages only: the
   landing page, the content pages, terms and privacy). On a project path `robots.txt` is ignored (3.2); `noindex` on sign-in
   and the workspace is what keeps them out of results.
2. Paste the landing page URL into a link-preview checker; check the title, description and the 1200x630 image. Previews are
   cached by the sites that show them, so re-check after any change to `og.png`.

**D. When the custom domain is added (2.4), also**

1. Pages, Custom domain: enter it and tick **Enforce HTTPS** (wait for the certificate), then repeat B against `<new-origin>` with an
   empty `<base path>`.
2. `NEXT_PUBLIC_BASE_PATH` empty in `build` and `e2e`; `NEXT_PUBLIC_SITE_ORIGIN` = `<new-origin>` in the `build` step of `pages.yml`
   (it is derived from the repository owner today). The icons and the preview image follow both.
3. `CORS_ORIGIN`, the Google authorized origin, `DRIVE_REDIRECT_URI` if used: `<new-origin>`; restart the core. Do not leave the
   old origin in either.
4. `curl -s https://<new-host>/robots.txt` now shows your rules at the host root; resubmit the sitemap in Search Console
   (a new property for the new origin). Consider dropping the `Disallow` lines for sign-in and the workspace in `app/robots.ts`
   so crawlers may fetch those pages and see `noindex` (4.2).
5. Edit the privacy page's "Other companies" entry for GitHub (the site is then served from wherever the domain points).

**E. The terms and privacy pages (`frontend/content/terms.md`, `privacy.md`) are drafts**

Every factual statement in the privacy page was checked against the backend code and the deployment files, so it says what the
software does when set up as this guide sets it up. Three kinds of thing still need a person.

*To supply or decide (the pages work without them, but a lawyer will usually want them):* a company or legal name for "we";
a postal address; the governing law and where disputes are heard; an age limit; whether and when paid plans start (the terms say
only that none is priced); a role address instead of a personal one (`config.json`, `content/terms.md`, `content/privacy.md`,
the pages are plain text, so edit all three together); a retention period for the free-trial records (below).

*For a lawyer to read, for the countries you serve:* the whole terms page (licence to process files, "we use them for nothing
else", the limit on responsibility, the right to change the terms by changing the date, suspension); the privacy page's
"Your files" sections if you serve people who have data-protection rights over their own or their clients' data (it names no
legal basis, no right of access or erasure, no processor or controller roles, and no data location, on purpose).

*Facts the pages state that depend on how the VM is set up; check each on the live system:*

1. Retention is 30 days: `RETENTION_DAYS=30` and `DEMO_RETENTION_HOURS=720` in `core.env`, the public tenant listed in
   `DEMO_CLIENT_IDS` (this is also what makes one person's jobs invisible to the next: "other people who sign in cannot see
   them"), and the nightly timer running: `systemctl list-timers 'lipiparse-retention@*'`.
2. Documents are read on the VM and sent nowhere else: every `modules.yaml` entry points at `127.0.0.1`.
3. The access log is the one in `deploy/Caddyfile` (no query strings, no `Authorization` or `Cookie`, 5 files of 10 MiB), and
   the units run `--no-access-log`.
4. A `policy:` line is in `modules.yaml` (A.5). The privacy page says the free-trial record holds the account ID, the IP address,
   the time and the pages used, and that deleting a job does not remove it. **Nothing deletes those rows.** Decide a period and
   add a job for it, or accept that they stay, and say which on the page.
5. Backups (1.9): a restored backup holds jobs that were deleted since. The privacy page does not mention backups yet. Backups
   now exist (encrypted, 14 days on the VM, `BACKUP_KEEP_DAYS`, plus whatever you keep off it): add a sentence with that retention.
6. "A party name cannot be deleted in the app yet: write to us and we will remove it": there is no delete button for a party,
   so you remove it by hand in `core.db`. Add the button, or change the sentence.
7. "We do not store your email address": true of the core and of `policy_demo` and `policy_plans`. A different policy module
   receives the email on each scan request, so check what any other one keeps.
