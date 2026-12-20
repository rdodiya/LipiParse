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
`ALLOWED_EMAIL_DOMAINS` or `ALLOWED_EMAILS`, `DEFAULT_CLIENT_ID`, `TRUSTED_PROXIES=127.0.0.1`. Google client id: Google
Cloud console, APIs and Services, Credentials, OAuth client ID, type Web application, authorized JavaScript origin
`https://<user>.github.io`. Put the same id in `public-config.json`. Meaning of every setting: `clients/example-client/README.md`.

`ALLOWED_EMAIL_DOMAINS` entries are Google Workspace domains: a token is accepted only when its `hd` claim matches, so a
personal Gmail account registered with a firm address is refused; list such people in `ALLOWED_EMAILS` instead.

**A public demo (`ALLOWED_EMAIL_DOMAINS=*`) must list its tenant in `DEMO_CLIENT_IDS`** (for example
`DEFAULT_CLIENT_ID=demo` and `DEMO_CLIENT_IDS=demo`, as in `clients/second-example`). Only then does each stranger see
just their own files; without it every signed-in user shares one workspace. The installer refuses the bundle otherwise.
Set `trial` in its `public-config.json` (`{"scans": 2, "pages": 3}` for `policy_demo`) so the sign-in page states the
real limits; without it the frontend makes no trial claim. The demo export carries a watermark and only the first
`DEMO_EXPORT_MAX_ROWS` rows (default 20, a placeholder until the PRD sets the number; set it in the `policy_demo`
module's environment).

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

Safe to repeat (it is how you deploy an update: `git pull` first). Expect one warning now: the OCR module cannot start
until step 6. The script ends by printing what it did not do.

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
`CORE_PORT` (add a site block per client). Keep `max_size` above `limits.maxFileMb` and at most 21MB.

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

## What has NOT been verified (no VM was available)

Everything below the unit-test level. Verified locally on Windows only: the registry reports each client's own module URL
(Python test and `deploy/test_two_clients.sh` under Git Bash), the installer's validation and `--dry-run` output, `bash -n`
of the installer, config-variable drift, the unit files' required directives and the Caddyfile's required lines (text
checks), and that the merged-process app passes the registry check. **Not run anywhere:** `install_client.sh` for real
(users, `/opt`, pip on Linux, `systemctl`), any systemd unit (so `MemoryMax`, `ProtectSystem=strict`, `IPAddressDeny`,
the `AssertPathExists` and the drop-ins are unchecked syntax-wise and behaviour-wise), the Caddyfile (never passed
`caddy validate`; the log `filter` syntax and Caddy's default handling of `X-Forwarded-For` are from memory of its docs),
the apt and Oracle firewall commands, `systemd-run` in step 9, the VM benchmark and every memory and pages-per-hour
number (the `MemoryMax` values are estimates from the laptop's 166 MB OCR peak and the PRD's 40 to 70 MB idle guess),
Google sign-in end to end, and the deployed Pages site.
