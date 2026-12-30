# Runbook: LipiParse on the Oracle VM (B11, steps 3 and 4)

Run these yourself on the VM. Nothing below was run on a VM: see "What has NOT been verified" at the end.
Placeholders in `<angle brackets>`: `<id>` client folder name, `<api-host>` the API domain, `<user>` the GitHub user or org.

Layout the installer creates: code and venv in `/opt/lipiparse` (root-owned), config in `/etc/lipiparse/<id>/`, data in
`/var/lib/lipiparse/<id>/`, shared module state in `/var/lib/lipiparse/modules/`, Tesseract data in
`/var/lib/lipiparse/tessdata/`. Users: `lipiparse` (modules) and `lipiparse-<id>` (that client's core, worker, retention).
Units: one templated `lipiparse-module@<folder>` (ocr_liteparse, doc_table, export_xlsx, policy_demo, compare_ledger, policy_plans; simpler than six
near-identical files, per-module port and memory limit live in `deploy/modules/<folder>.conf`), plus
`lipiparse-core@<id>`, `lipiparse-worker@<id>`, `lipiparse-retention@<id>` and its timer. `policy_plans` is optional and needs
two files you create first (`/etc/lipiparse/policy_plans.yaml`, and `/etc/lipiparse/policy_plans.env` for its operator token):
see `backend/modules/policy_plans/README.md`, "Deploy".

## 1. Provision the VM

```
free -m; swapon --show            # expect about 1 GB RAM and the 6 GB swap file (PRD 7); if no swap, create it before going on
python3 --version                 # must be 3.12 or newer (Ubuntu 24.04 has it)
sudo apt update && sudo apt install -y python3-venv git curl
git --version                     # 2.42 or newer: this repository uses SHA-256 object ids
```

Caddy (the official apt repository; check Caddy's install page for the current lines before running):

```
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy
```

Open ports 80 and 443: in the Oracle VCN security list (ingress, TCP) **and** on the VM (Oracle's Ubuntu images ship
restrictive iptables rules: `sudo iptables -I INPUT 6 -p tcp --dport 80 -j ACCEPT`, the same for 443, then
`sudo netfilter-persistent save`). Point a DNS `A` record for `<api-host>` at the VM's public IP.

## 2. Get the code

```
git clone https://github.com/<user>/LipiParse.git ~/LipiParse && cd ~/LipiParse
```

## 3. Create the client bundle (outside the repo)

```
mkdir -p ~/clients && cp -r clients/example-client ~/clients/<id> && cd ~/clients/<id>
cp core.env.example core.env && chmod 600 core.env
nano core.env public-config.json modules.yaml service.env
```

Set `CORS_ORIGIN=https://<user>.github.io` (origin only: no `/LipiParse`, no trailing slash), `GOOGLE_CLIENT_ID`,
`ALLOWED_EMAIL_DOMAINS` or `ALLOWED_EMAILS`, `DEFAULT_CLIENT_ID`, `TRUSTED_PROXIES=127.0.0.1`, `FILE_KEY` (below). Google client id: Google
Cloud console, APIs and Services, Credentials, OAuth client ID, type Web application, authorized JavaScript origin
`https://<user>.github.io`. Put the same id in `public-config.json`. Meaning of every setting: `clients/example-client/README.md`.

`ALLOWED_EMAIL_DOMAINS` entries are Google Workspace domains: a token is accepted only when its `hd` claim matches, so a
personal Gmail account registered with a firm address is refused; list such people in `ALLOWED_EMAILS` instead.

**A public demo (`ALLOWED_EMAIL_DOMAINS=*`) must list its tenant in `DEMO_CLIENT_IDS`** (for example
`DEFAULT_CLIENT_ID=demo` and `DEMO_CLIENT_IDS=demo`, as in `clients/second-example`). Only then does each stranger see
just their own files; without it every signed-in user shares one workspace. The installer refuses the bundle otherwise.
Set `trial` in its `public-config.json` (`{"scans": 10, "pages": 5}` for `policy_demo`) so the sign-in page states the
real limits; without it the frontend makes no trial claim. The demo export carries a watermark and only the first
`DEMO_EXPORT_MAX_ROWS` rows (default 100, the January 2027 alpha value; set it in the `policy_demo`
module's environment).

### File encryption key (required: `FILE_KEY`)

Every stored file (the original upload and its converted copies) is gzipped, then encrypted with AES-256-GCM under
`FILE_KEY`. The same key also encrypts the database `core.db` and its WAL (SQLCipher, under a key derived from
`FILE_KEY`). The installer refuses a bundle without a valid key, and the core, the worker and the retention job refuse to
start without one.
The key is a secret: it lives in `core.env` only (never in the repository), and the installer never prints it, even when
it is wrong (the message names only the variable).

**Generate** one key per client, on the VM:

```
python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Paste it as `FILE_KEY=<key>` in the bundle's `core.env` (44 characters, ending in `=`).

**Back it up, apart from the file backups.** **Lost key = lost everything:** accounts, history, parsed data and files.
There is no recovery, because the key is not derived from anything. Keep a copy in a password manager or vault that is not part of the backups of
`/var/lib/lipiparse` and `/etc/lipiparse`; a backup that holds both the files and the key protects nothing. Do not
paste it into tickets or chat.

**Install and conversion.** Each installer run, after validating the bundle and before it changes anything, stops this
client's retention timer, core and worker (so a crashing old core cannot restart on the new code and unconverted files,
and retention cannot delete files mid-conversion). Later it runs `python -m core.encrypt_files` as the client's service
user `lipiparse-<id>` in a clean environment (`env -i`: a `FILE_KEY` exported in your shell cannot override `core.env`;
every file stays owned by that user, which reads `core.env` through its group, mode 640 `root:lipiparse-<id>`, and the
code, which is world-readable), and only then starts the services again. It converts files written before encryption
(`.gz` or raw) to `.enc`, and removes a source only after the encrypted copy reads back equal to it. The client is down
for the whole run (seconds on a small data folder; longer with many files or a slow pip install). After the files it runs
`python -m core.rekey_db` the same way, which moves `core.db` to the first key in `FILE_KEY` (a no-op when there is no
database yet or it already uses that key). An unencrypted `core.db` is not converted: the install stops with a message.
On a first install there is nothing to stop, no files to convert and no database to re-key.

**If the install fails after the stop** (the conversion, but also pip, a full disk, or a problem the validation could
not see), what is left behind is: this client's retention timer, core and worker **stopped**; the new code possibly
already installed in `/opt/lipiparse/backend`; modules and other clients untouched. The services are still *enabled*,
so a reboot would start them on unconverted files (which are not served: the jobs look missing). Until it is resolved:

```
sudo systemctl disable lipiparse-core@<id> lipiparse-worker@<id> lipiparse-retention@<id>.timer
```

The next successful installer run enables and starts them again. A failed conversion prints a
`FAILED <path>: <ErrorType>` line for each file it could not convert and exits non-zero. The failing files are still
where they were: nothing is deleted unless its encrypted copy was verified. Resolve each by its `<ErrorType>`:

- `StorageError`, three causes, all kept for you to judge: the file differs from an encrypted copy already beside it
  (decide which is right, delete the other); an existing `.enc` cannot be decrypted (the `FILE_KEY` in `core.env` is
  not the one it was written with: put the right key back, in the `new,old` form; a lost key means that file is lost);
  or the read-back after writing did not match (disk trouble: check `df -h` and the kernel log, then retry; if it
  repeats, stop and investigate before deleting anything).
- `ValueError`: the file name is not one LipiParse writes (for example `.DS_Store`, an editor backup, or any stray
  file in the folder). It is not a stored document: move it out of the files folder or delete it.
- `OSError`: permissions or a full disk (`ls -l`, `df -h`). Files in the data folder must belong to `lipiparse-<id>`.
- `BadGzipFile`, `EOFError`, `zlib.error`: the source is corrupt. Restore it from backup, or remove it if not needed.

Then run the same installer command again: it is safe to repeat, finished files are skipped, and when every file
converts it starts the services. To run only the conversion:
`sudo runuser -u lipiparse-<id> -- env -i PATH=/usr/bin:/bin CORE_ENV=/etc/lipiparse/<id>/core.env DATA_DIR=/var/lib/lipiparse/<id> sh -c 'umask 077 && cd /opt/lipiparse/backend && /opt/lipiparse/venv/bin/python -m core.encrypt_files'`
and, the same way, the database re-key (it prints `no core.db yet`, `core.db already uses the first FILE_KEY key` or
`core.db re-keyed to the first FILE_KEY key`; it exits 1 with a message if no key in `FILE_KEY` opens `core.db`):
`sudo runuser -u lipiparse-<id> -- env -i PATH=/usr/bin:/bin CORE_ENV=/etc/lipiparse/<id>/core.env DATA_DIR=/var/lib/lipiparse/<id> sh -c 'umask 077 && cd /opt/lipiparse/backend && /opt/lipiparse/venv/bin/python -m core.rekey_db'`
(as the service user, never as root, or the files it writes belong to root and the core cannot read them; run both with
the services stopped, because a running core keeps the key it started with).

**The code is shared by every client on the VM** (`/opt/lipiparse/backend` is replaced by any client's installer run),
so every client needs its own `FILE_KEY`, and **every client's installer must be run again**. Add `FILE_KEY` to all
bundles first, dry-run each, then install each one straight away: after the first run, another client's running core
still works from memory, but its next restart (a crash, a reboot) fails without a key, and its old files are not
readable until its own installer has converted them. Its retention timer fails without a key too: it opens the
encrypted database.

**Rotation.** Put the new key first: `FILE_KEY=<new>,<old>` (comma, no spaces) and re-run that client's installer. The
database moves to the new key at once (the installer re-keys it). New files use the new key; old files still decrypt
with the old one. Existing files are not re-encrypted, so `<old>` must stay in the list while they exist: remove `<old>`
only after retention has deleted every file written under it (`RETENTION_DAYS` after the rotation, longer if some
tenant keeps files past that; if unsure, keep it). A key that may have leaked cannot be retired this way until those
files are gone or re-encrypted (a re-encrypt pass is not built). Keep the backup copy of the key list in step with
`core.env`.

**The `sqlite3` command-line tool cannot read `core.db`.** It is encrypted: `sqlite3 core.db` reports "file is not a
database". Do not try to open it with a key you type on the command line.

**Backups.** See "Backups and restore" below: a nightly encrypted archive (`deploy/backup_client.sh`), with a restore
script. The key rules stay: the backed-up `core.db` is encrypted, so a copy is useless without `FILE_KEY`; keep that key
backup separate as above.

**No rollback below this release.** Older code cannot read `.enc` files, and its retention would never delete them
(it only knows `.gz` and raw names). A decrypt pass is not built, so do not install an older release over converted
clients.

**Earlier copies stay plaintext.** Backups and disk snapshots taken before the conversion hold the files in the clear,
and deleting a file does not scrub its disk blocks. Expire or delete those backups and snapshots; only data written
after the conversion is protected.

**Release order.** Run the installer for every client on the VM before the website changes reach `main`: GitHub Pages
deploys on every push to `main`, and the site says uploaded files are encrypted.

### Google Drive (optional, off by default)

Leave it off until the owner has done the Google side (PRD question 20): an OAuth consent screen asking only for
`https://www.googleapis.com/auth/drive.file`, Google's app verification for it, and a **separate** Web OAuth client with
the redirect URI below as an authorized redirect URI. Then, in `core.env` (chmod 600): `DRIVE_ENABLED=1`,
`DRIVE_CLIENT_ID`, `DRIVE_CLIENT_SECRET`, `DRIVE_REDIRECT_URI` (the frontend page that finishes the connection, for
example `https://<user>.github.io/LipiParse/workspace/settings/`) and `DRIVE_TOKEN_KEY`, generated on the VM with
`/opt/lipiparse/venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
Back the key up with the database: without it the stored tokens cannot be read and every user must connect again.
The core and the worker refuse to start with Drive on and any of these missing or a malformed key. The frontend's
Settings page does the redirect and the callback (see `frontend/README.md`); real Google OAuth has not been
exercised.

## 4. Dry run

```
cd ~/LipiParse && sudo sh deploy/install_client.sh --dry-run ~/clients/<id>
```

It validates the bundle and prints every action. Fix whatever it reports; nothing has changed on the VM yet.

## 5. Install

```
sudo sh deploy/install_client.sh ~/clients/<id>
```

Safe to repeat (it is how you deploy an update: `git pull` first). It also converts stored files to encrypted storage
(see "File encryption key" in step 3). It stops this client's services first; if it fails later they stay stopped.
Expect one warning now: the OCR module cannot start until step 6. The script ends by printing what it did not do.

## 6. Seed the OCR traineddata (operator step)

Tesseract downloads `eng`, `hin` and `guj` on first use otherwise (about 36 MB). The OCR unit has no outbound network
and refuses to start without the files, so seed them from files you can verify. This repo pins no download URL, so
none is embedded. Use the files the B4 benchmark used, from the laptop (`%APPDATA%\tesseract-rs\tessdata`), and compare
checksums. SHA-256 of those laptop files:

```
8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba  eng.traineddata
bd2e65a2184af08a167b0be2439e91fa5edbc4394399ca2f692b843ae26e78d6  hin.traineddata
8cbb1d139b63434b9e1154a3b51930a74ec1c9a6251b95d86d74d7f1cd706ed6  guj.traineddata
```

```
# on the laptop (Git Bash):  scp /c/Users/<you>/AppData/Roaming/tesseract-rs/tessdata/*.traineddata ubuntu@<vm>:/tmp/
# on the VM:
cd /tmp && cat > SHA256SUMS <<'EOF'
8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba  eng.traineddata
bd2e65a2184af08a167b0be2439e91fa5edbc4394399ca2f692b843ae26e78d6  hin.traineddata
8cbb1d139b63434b9e1154a3b51930a74ec1c9a6251b95d86d74d7f1cd706ed6  guj.traineddata
EOF
sha256sum -c SHA256SUMS && sudo install -m 644 -o root -g root eng.traineddata hin.traineddata guj.traineddata /var/lib/lipiparse/tessdata/
sudo systemctl restart lipiparse-module@ocr_liteparse
```

## 7. Caddy

Edit `deploy/Caddyfile`: replace `api.example.invalid` with `<api-host>`, the ACME email, and the port with the client's
`CORE_PORT` (add a site block per client). Keep `max_size` above `limits.maxFileMb` and at most 1MB above `OCR_MAX_FILE_MB` (DEPLOYMENT.md, "Size and processing limits").

```
sudo cp deploy/Caddyfile /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo mkdir -p /var/log/caddy && sudo chown caddy:caddy /var/log/caddy
sudo systemctl reload caddy; sudo systemctl status caddy --no-pager
```

## 8. First-boot checks

```
systemctl list-units 'lipiparse-*' --no-pager                       # modules, core, worker active; timer waiting
curl -s http://127.0.0.1:<CORE_PORT>/status                          # core ok; every module "status":"ok"
curl -si https://<api-host>/public-config                            # 200, valid TLS, brand and limits of this client
journalctl -u 'lipiparse-*' -n 80 --no-pager                         # no tracebacks; no document text
systemd-analyze security lipiparse-core@<id>.service | tail -3       # sandbox score, for the record
sudo -u lipiparse test -r /var/lib/lipiparse/tessdata/eng.traineddata && echo tessdata readable
```

If the OCR module fails with a permission error under `ProtectSystem=strict` (LiteParse writing a cache), add the path
it names to `ReadWritePaths=` in `deploy/modules/ocr_liteparse.conf` and re-run step 5. This could not be tried locally.

## 9. Benchmark on the VM (B4 again) and record it (PRD questions 7, 9, 17)

Copy the same 20 sample pages as the laptop run (they are not in the repo) to `/var/tmp/lipi-samples` (readable by user
`lipiparse`). Run the benchmark inside the OCR module's memory limit so a number that does not fit shows up as a kill:

```
sudo systemd-run --pty --wait --collect -p User=lipiparse -p WorkingDirectory=/opt/lipiparse/backend \
  -p Environment=OCR_TESSDATA=/var/lib/lipiparse/tessdata -p MemoryMax=320M \
  /opt/lipiparse/venv/bin/python -m modules.ocr_liteparse.bench /var/tmp/lipi-samples
```

It prints seconds per page and peak RSS per file and in total. Pages per hour for the single OCR worker is
`3600 / (s/page of the TOTAL line)`. Also push a few files through the running module and read its peak under the real
unit: `curl -s --data-binary @page.pdf http://127.0.0.1:8101/extract | wc -c`, then
`systemctl show -p MemoryCurrent -p MemoryPeak -p MemorySwapPeak lipiparse-module@ocr_liteparse`.

Idle memory per process (all units running, no job queued; `MemoryCurrent` includes page cache, so also read RSS):

```
free -m
for u in $(systemctl list-units 'lipiparse-*.service' --state=running --plain --no-legend | awk '{print $1}'); do
  pid=$(systemctl show -p MainPID --value "$u")
  echo "$u  MemoryCurrent=$(systemctl show -p MemoryCurrent --value "$u")  $(grep -E 'VmRSS|VmSwap' /proc/$pid/status | tr -s ' \t\n' ' ')"
done
ps -eo pid,rss,cmd --sort=-rss | grep -E 'uvicorn|core.worker|caddy' | grep -v grep
```

Write the numbers into `backend/modules/ocr_liteparse/context.md`, section "VM benchmark (B11)", replacing each TODO.
Then lower or raise each `MemoryMax` in `deploy/modules/*.conf` and the units to measured peak plus about 50 percent.

## 10. GitHub side

1. Repository Settings, Pages, Source: **GitHub Actions**.
2. Settings, Secrets and variables, Actions, Variables: new repository variable `NEXT_PUBLIC_API_ORIGIN` = `https://<api-host>`
   (scheme and host only). The workflow bakes it into the CSP `connect-src`.
3. `frontend/public/config.json` must be `{"apiBase":"https://<api-host>"}`, the same origin (`npm run check:out` fails the
   build otherwise). Commit and push to `main`; the Pages workflow builds and deploys.
   After that, local runs also read this file: keep the `localhost` value in your working copy for local work and do not commit it.
4. The site is at `https://<user>.github.io/LipiParse/`. The API's `CORS_ORIGIN` is `https://<user>.github.io` (no path).

## 11. Verification (plan Step 4): from the deployed Pages site

- [ ] The site loads; the browser console shows no CSP or CORS error.
- [ ] Sign in with an allowed Google account: reaches the workspace. A non-allowed account is refused (403).
- [ ] Upload a small PDF: queued, running, done; the original and the extracted grid show.
- [ ] Export Excel, CSV and Markdown: each downloads and opens; the cells are right.
- [ ] History lists the job; search finds a word from it; delete removes it.
- [ ] A foreign origin is rejected (CORS is enforced by the core, not Caddy):
  ```
  curl -si https://<api-host>/public-config -H 'Origin: https://evil.example'
  ```
  expect `HTTP/2 403` and `{"code":"forbidden_origin",...}`. The allowed origin gets `200` and
  `access-control-allow-origin: https://<user>.github.io`. A request with no `Origin` header (curl) is not a browser
  request and is allowed; it still needs the bearer token for everything but `/public-config` and `/status`.
- [ ] No token: `curl -si https://<api-host>/jobs` returns `401` with `"code":"unauthorized"`.
- [ ] Oversize body stops at Caddy: `head -c 13000000 /dev/zero | curl -s -o /dev/null -w '%{http_code}\n' --data-binary @- https://<api-host>/jobs` returns `413`.
- [ ] Logs hold no query strings or content: search for a word in the app, then
  `sudo grep -c '?' /var/log/caddy/lipiparse-access.log` shows no `uri` with a `?`; `journalctl -u 'lipiparse-*'` shows no document text.
- [ ] `sudo systemctl kill -s KILL lipiparse-module@doc_table` and it is back within seconds; after `sudo reboot` everything returns.
- [ ] `sudo systemctl start lipiparse-retention@<id>.service; journalctl -u lipiparse-retention@<id> -n 20` runs clean; `systemctl list-timers 'lipiparse-*'` shows the next 02:15.
- [ ] Forged `X-Forwarded-For` does not change the IP the policy sees (demo only): from a second network send `-H 'X-Forwarded-For: 1.2.3.4'` repeatedly with the demo bundle and confirm the per-IP limit still applies to your real address.

## 12. If the processes plus OCR exceed 1 GB

Read the numbers from step 9 first. If the sum of idle RSS plus the OCR peak plus the OS does not fit:

1. Merge the low-use modules into one process. `deploy/merged_modules.py` serves `doc_table`, `export_xlsx`, `policy_demo` and `compare_ledger`
   under `/doc_table`, `/export`, `/policy`, `/compare` in one uvicorn; the contract is unchanged (a test in `backend/tests/test_two_clients.py`
   checks the registry accepts all three). Copy it to `/opt/lipiparse/merged_modules.py` and add a drop-in
   `/etc/systemd/system/lipiparse-module@merged.service.d/10-module.conf`:
   ```
   [Service]
   Environment=PORT=8109 POLICY_DEMO_DB=/var/lib/lipiparse/modules/policy_demo.db PYTHONPATH=/opt/lipiparse
   ReadWritePaths=/var/lib/lipiparse/modules
   MemoryMax=192M
   ExecStart=
   ExecStart=/opt/lipiparse/venv/bin/python -m uvicorn --factory merged_modules:create_app --host 127.0.0.1 --port ${PORT} --no-access-log
   ```
   Point `modules.yaml` at it (`document.table: http://127.0.0.1:8109/doc_table`, `export: .../export`, `policy: .../policy`, `compare: .../compare`),
   re-run step 5, `sudo systemctl enable --now lipiparse-module@merged`, and `sudo systemctl disable --now` the three separate modules.
   The installer's module auto-enable looks for the shipped ports, so it will not re-enable them for URLs on 8109.
   A second client may share the merged process.
   `policy_plans` (port 8107, `MemoryMax=64M`) is not in the merged process: it refuses to start without its config, so it
   stays its own small unit and keeps its own `policy` URL (`policy: http://127.0.0.1:8107`) when the others are merged.
2. Still too tight: leave `policy` out of `modules.yaml` for clients that need no limits (everything is allowed); keep one client per VM; or scale the VM (PRD 8.5).
3. Re-run step 9 and fill the table.

## Backups and restore

What a backup is: one archive per night per client, `lipiparse-<id>-<UTC time>.tar.gz.enc`, in
`/var/backups/lipiparse/<id>/` (root only), made by `deploy/backup_client.sh` (installed as `/opt/lipiparse/bin/lipiparse-backup`)
and run by `lipiparse-backup@<id>.timer` at 03:30, after the 02:15 retention run. It holds:

- `core.db`: a consistent copy taken with SQLite's online backup API (`python -m core.backup_db core`), so the core and the
  worker **keep running** and the copy includes every committed write, WAL included. Never `cp` a live `core.db`. The copy
  is still SQLCipher-encrypted under the same key.
- `files/`: the stored documents (already `.enc`, AES-256-GCM under `FILE_KEY`). They expire after 30 days, so this is
  the part that grows; the database is copied first, so a job row never points at a file the archive lacks (the reverse, a file
  with no row, is harmless).
- `modules/policy_demo.db`, `modules/policy_plans.db` when they exist (the free-trial and pack counters; shared by every
  client on the VM).
- `config/`: `modules.yaml`, `public-config.json`, `service.env`. **Never `core.env`, never `secrets/`.**
- `MANIFEST`.

The whole archive is then encrypted with `openssl enc -aes-256-cbc -pbkdf2 -iter 600000` under a passphrase read from
`/etc/lipiparse/backup.pass`, read back (decrypted and listed) before it is kept, and a `.sha256` is written beside it.
Archives older than 14 days (`BACKUP_KEEP_DAYS`, or `--keep`) are deleted, only after a new one succeeded. The `.sha256` guards
against corruption; it is not an authenticity check, so keep the archives where only you can write.

**Two secrets are NOT in the archive and not on the VM's backup folder, and without both a backup is useless:**
`FILE_KEY` (and `DRIVE_TOKEN_KEY` if Drive is on) from `core.env`, and the backup passphrase. Keep both in a password manager,
apart from each other's storage and apart from any copy of the archives. A backup that sits beside its keys protects nothing.

**One-time setup** (the installer installs the units and warns while the passphrase is missing; until then the nightly run fails
loudly in `systemctl --failed`, rather than quietly doing nothing):

```
sudo sh -c 'umask 077; head -c 32 /dev/urandom | base64 > /etc/lipiparse/backup.pass'
sudo cat /etc/lipiparse/backup.pass        # copy it into the password manager now
sudo systemctl start lipiparse-backup@<id>.service && journalctl -u lipiparse-backup@<id> -n 20     # first run by hand
sudo ls -l /var/backups/lipiparse/<id>/
```

The run prints the archive path, size and SHA-256. Manual run: `sudo sh deploy/backup_client.sh [--out DIR] [--keep DAYS] [--passfile FILE] <id>`.
Settings: `BACKUP_DIR`, `BACKUP_KEEP_DAYS`, `BACKUP_PASSFILE` (environment of a drop-in, `sudo systemctl edit lipiparse-backup@.service`).

**Copy it off the VM (manual; the repository holds no credentials).** The VM's disk is one failure; an Oracle boot-volume
backup is a second layer, not a replacement. Examples, from your own machine or a cron job there:

```
rsync -a --include='lipiparse-<id>-*' --exclude='*' -e ssh <user>@<vm>:/var/backups/lipiparse/<id>/ ~/lipiparse-backups/<id>/   # needs a read-only login on the VM
# or on the VM, with an rclone remote you configured yourself (rclone config; credentials stay in ~/.config/rclone, not here):
sudo rclone copy /var/backups/lipiparse/<id> <remote>:lipiparse-backups/<id> --include 'lipiparse-<id>-*'
```

Copy each archive **with its `.sha256`**. The archives are encrypted, so a cloud bucket without the passphrase learns nothing,
but a privacy page that promises deletion after 30 days must account for these copies: a restored backup holds jobs deleted since.
Set the off-VM retention to match (`BACKUP_KEEP_DAYS` covers the VM only).

**Restore** (do a rehearsal on a spare VM or a spare client id before you need it; none has been run on a VM yet):

```
sudo systemctl stop lipiparse-retention@<id>.timer lipiparse-retention@<id>.service lipiparse-core@<id> lipiparse-worker@<id>
sudo sh deploy/restore_client.sh --stage-only <id> /path/to/lipiparse-<id>-<time>.tar.gz.enc    # checks only, touches nothing live
sudo sh deploy/restore_client.sh <id> /path/to/lipiparse-<id>-<time>.tar.gz.enc
sudo systemctl start lipiparse-core@<id> lipiparse-worker@<id> lipiparse-retention@<id>.timer
```

It verifies the `.sha256`, decrypts into a staging folder (`/var/lib/lipiparse/restore-<id>-<time>`), checks that the `FILE_KEY` in
`/etc/lipiparse/<id>/core.env` opens the database copy and that the archive is for this client, then puts `core.db` and `files/`
in place. It **refuses while the client's core, worker or retention is running** unless `--force` (a running core keeps the old
database open and would overwrite the restored one). Replaced data is kept as `core.db.pre-restore-<time>` and
`files.pre-restore-<time>`; a stale `-wal` is moved aside, never replayed into the restored database. The policy databases are
only unpacked into staging unless you pass `--with-modules` (they are shared by every client). Config is never restored; compare
`<staging>/config` with `/etc/lipiparse/<id>/`. A restore onto a new VM: run `install_client.sh` first (it creates the user and
folders), put the original `FILE_KEY` list in `core.env`, then restore. Wrong key, wrong passphrase, a damaged or foreign archive:
it stops before changing anything. Check afterwards: `/status`, History, an old job's file; then delete the staging folder and the
`*.pre-restore-*` copies (they are not covered by the retention run).

**Reading an archive by hand** (no script): `openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass file:/etc/lipiparse/backup.pass -in <archive> | tar -xzf - -C <empty folder>`.

## What has NOT been verified (no VM was available)

*Update 30 December 2026: `install_client.sh` was run once on an Oracle VM (client `alpha`) and the services came up; the live checks and the tessdata checksums passed, per `docs/jan-release-and-firm-roadmap.md`. The list below was written before that run and has not been re-ticked item by item. The VM OCR benchmark, Google sign-in end to end and the second-client install are still not done.*

Everything below the unit-test level. Verified locally on Windows only: the registry reports each client's own module URL
(Python test and `deploy/test_two_clients.sh` under Git Bash), the installer's validation and `--dry-run` output, `bash -n`
of the installer, config-variable drift, the unit files' required directives and the Caddyfile's required lines (text
checks), and that the merged-process app passes the registry check. **Not run anywhere:** `install_client.sh` for real
(users, `/opt`, pip on Linux, `systemctl`, and the file-conversion step: `systemctl stop`, `runuser` as the service user,
that user's read access to `core.env` and the code), any systemd unit (so `MemoryMax`, `ProtectSystem=strict`, `IPAddressDeny`,
the `AssertPathExists` and the drop-ins are unchecked syntax-wise and behaviour-wise), the Caddyfile (never passed
`caddy validate`; the log `filter` syntax and Caddy's default handling of `X-Forwarded-For` are from memory of its docs),
the apt and Oracle firewall commands, `systemd-run` in step 9, the VM benchmark and every memory and pages-per-hour
number (the `MemoryMax` values are estimates from the laptop's 166 MB OCR peak and the PRD's 40 to 70 MB idle guess),
Google sign-in end to end, and the deployed Pages site. **Backups:** the scripts and `core.backup_db` are tested end to end
(`backend/tests/test_backup_restore.py`, a real encrypted database, run under Git Bash on Windows); never run: the two units
(`lipiparse-backup@`), `runuser` to the service users (and to `lipiparse`, the owner of the policy databases), a backup as
root on Ubuntu, the nightly timer, and a restore onto a second VM. Try each once (`sudo systemctl start lipiparse-backup@<id>`,
then a `--stage-only` restore, then a full restore on a spare machine).
