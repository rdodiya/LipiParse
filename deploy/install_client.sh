#!/bin/sh
# Install (or update) one client bundle on this VM: users, code, venv, config, systemd units, retention timer.
#
#   sudo sh deploy/install_client.sh [--dry-run] clients/<client-id>
#
# The folder holds core.env (copied from core.env.example and filled in ON THE VM, never committed), service.env,
# modules.yaml and public-config.json. Every required value is validated BEFORE anything is changed. Safe to re-run:
# it updates the code and config and restarts the client's services. --dry-run validates and prints the actions only
# (no root needed, nothing touched). Layout and reasons: deploy/RUNBOOK.md.
set -eu

PIP_INDEX=https://pypi.org/simple   # always the public index, never a private mirror
PREFIX=/opt/lipiparse               # code (root-owned, read-only to services) and the venv
ETC=/etc/lipiparse                  # config per client
VAR=/var/lib/lipiparse              # data per client, plus modules/ and tessdata/
UNITS=/etc/systemd/system
TESSDATA=$VAR/tessdata              # OCR_TESSDATA in deploy/modules/ocr_liteparse.conf

usage() { echo "usage: $0 [--dry-run] <client-folder>" >&2; exit 2; }
die() { echo "ERROR: $*" >&2; exit 1; }

dry=0
while [ $# -gt 0 ]; do
  case $1 in
    --dry-run) dry=1; shift ;;
    -h|--help) usage ;;
    -*) echo "unknown option: $1" >&2; usage ;;
    *) break ;;
  esac
done
[ $# -eq 1 ] || usage

here=$(cd "$(dirname "$0")" && pwd)
repo=$(dirname "$here")
[ -d "$1" ] || die "client folder not found: $1"
bundle=$(cd "$1" && pwd)
client=$(basename "$bundle")
# 'lipiparse-<client>' must fit in a 31 character user name.
printf '%s' "$client" | grep -Eq '^[a-z][a-z0-9-]{0,19}$' || die "client folder name '$client' must be 1 to 20 characters: lowercase letters, digits, '-', starting with a letter"

if [ "$dry" -eq 0 ] && [ "$(id -u)" -ne 0 ]; then
  die "must run as root (sudo). Use --dry-run to preview without root."
fi

# ---------------------------------------------------------------- 1. validate everything first, change nothing
errors=0
bad() { echo "ERROR: $*" >&2; errors=$((errors + 1)); }

# val FILE KEY: the value of KEY=VALUE (last line wins, like core/config.py read_env_file; comments skipped)
val() {
  awk -v k="$2" '
    /^[ \t]*#/ { next }
    { i = index($0, "="); if (i == 0) next
      key = substr($0, 1, i - 1); gsub(/[ \t]/, "", key)
      if (key == k) { v = substr($0, i + 1); sub(/^[ \t]+/, "", v); sub(/[ \t\r]+$/, "", v); r = v } }
    END { print r }' "$1"
}
is_placeholder() { printf '%s' "$1" | grep -Eiq 'example|replace|changeme|your[-_ ]|\.invalid|<.*>'; }
# need KEY: set, non-empty and not a placeholder; the value is left in $v
need() {
  v=$(val "$bundle/core.env" "$1")
  if [ -z "$v" ]; then bad "$1 is missing or empty in core.env"; return 1; fi
  if is_placeholder "$v"; then bad "$1 is still a placeholder in core.env: $v"; return 1; fi
}

for f in core.env service.env modules.yaml public-config.json; do
  if [ ! -f "$bundle/$f" ]; then
    if [ "$f" = core.env ] && [ -f "$bundle/core.env.example" ]; then
      bad "core.env is missing: copy core.env.example to core.env and fill it in (core.env is never committed)"
    else
      bad "$f is missing in $bundle"
    fi
  fi
done

if [ -f "$bundle/core.env" ]; then
  if need GOOGLE_CLIENT_ID; then
    printf '%s' "$v" | grep -Eq '^[A-Za-z0-9._-]+\.apps\.googleusercontent\.com$' || bad "GOOGLE_CLIENT_ID does not look like a Google OAuth client id (<id>.apps.googleusercontent.com)"
  fi
  if need CORS_ORIGIN; then
    printf '%s' "$v" | grep -Eq '^https://[A-Za-z0-9.-]+(:[0-9]+)?$' || bad "CORS_ORIGIN must be https://host with no path and no trailing slash (the Pages origin): $v"
    printf '%s' "$v" | grep -Eiq 'localhost|127\.0\.0\.1' && bad "CORS_ORIGIN must not be a local address on a VM: $v"
  fi
  if need DEFAULT_CLIENT_ID; then
    printf '%s' "$v" | grep -Eq '^[A-Za-z0-9_-]{1,64}$' || bad "DEFAULT_CLIENT_ID may hold only letters, digits, '-' and '_' (1 to 64)"
    [ "$v" != default ] || bad "DEFAULT_CLIENT_ID must name this client, not 'default'"
  fi
  # FILE_KEY encrypts every stored file. Its value is never printed, even when wrong (need() would echo it), and never
  # held in a shell variable or an argument: the value only travels through pipes, so `sh -x` cannot trace it.
  if ! val "$bundle/core.env" FILE_KEY | grep -q .; then
    bad "FILE_KEY is missing or empty in core.env (generate one: deploy/RUNBOOK.md, 'File encryption key')"
  else
    val "$bundle/core.env" FILE_KEY | grep -Eq '^[A-Za-z0-9_-]{43}=(,[A-Za-z0-9_-]{43}=)*$' || bad "FILE_KEY must be one or more 32-byte urlsafe base64 keys (43 characters and '='), comma separated; the value is not shown (generate one: deploy/RUNBOOK.md)"
  fi
  domains=$(val "$bundle/core.env" ALLOWED_EMAIL_DOMAINS)
  emails=$(val "$bundle/core.env" ALLOWED_EMAILS)
  if [ -z "$domains" ] && [ -z "$emails" ]; then
    bad "ALLOWED_EMAIL_DOMAINS or ALLOWED_EMAILS must be set: with both empty nobody can sign in"
  else
    ! is_placeholder "$domains" || bad "ALLOWED_EMAIL_DOMAINS is still a placeholder in core.env: $domains"
    ! is_placeholder "$emails" || bad "ALLOWED_EMAILS is still a placeholder in core.env: $emails"
  fi
  case ",$(printf '%s' "$domains" | tr -d ' ')," in
    *,\*,*)  # a public demo: strangers share the tenant, so it must be scoped per user (DEMO_CLIENT_IDS)
      case ",$(val "$bundle/core.env" DEMO_CLIENT_IDS | tr -d ' ')," in
        *",$(val "$bundle/core.env" DEFAULT_CLIENT_ID),"*) ;;
        *) bad "ALLOWED_EMAIL_DOMAINS=* (a public demo) needs DEFAULT_CLIENT_ID in DEMO_CLIENT_IDS, or strangers would see each other's files" ;;
      esac ;;
  esac
  [ "$(val "$bundle/core.env" TRUSTED_PROXIES)" = 127.0.0.1 ] || bad "TRUSTED_PROXIES must be exactly 127.0.0.1 (Caddy on this VM is the only proxy; the core would otherwise see Caddy's address as every user's IP)"
  case $(val "$bundle/core.env" DEV_LOGIN | tr 'A-Z' 'a-z') in
    ""|0|false|no|off) ;;
    *) bad "DEV_LOGIN must be off on a VM (it accepts a fixed token)" ;;
  esac
  for k in RETENTION_DAYS DEMO_RETENTION_HOURS MAX_REQUEST_BODY_KB MAX_CONCURRENT_UPLOADS MAX_MODULE_RESPONSE_MB MAX_STORED_JOBS_PER_USER MAX_STORED_MB_PER_USER; do
    v=$(val "$bundle/core.env" "$k")
    [ -z "$v" ] || printf '%s' "$v" | grep -Eq '^[1-9][0-9]*$' || bad "$k must be a whole number of at least 1"
  done
  for k in RATE_LIMIT_IP_PER_MIN RATE_LIMIT_STATUS_PER_MIN RATE_LIMIT_USER_PER_MIN RATE_LIMIT_JOBS_PER_MIN RATE_LIMIT_PASSWORD_ATTEMPTS; do
    v=$(val "$bundle/core.env" "$k")
    [ -z "$v" ] || printf '%s' "$v" | grep -Eq '^[0-9]+$' || bad "$k must be a whole number, 0 or more (0 switches that limit off)"
  done
fi

port=""
if [ -f "$bundle/service.env" ]; then
  port=$(val "$bundle/service.env" CORE_PORT)
  if printf '%s' "$port" | grep -Eq '^[0-9]{4,5}$' && [ "$port" -ge 1024 ] && [ "$port" -le 65535 ]; then
    for other in "$ETC"/*/service.env; do
      [ -f "$other" ] || continue
      [ "$(basename "$(dirname "$other")")" = "$client" ] && continue
      [ "$(val "$other" CORE_PORT)" != "$port" ] || bad "CORE_PORT $port is already used by $(basename "$(dirname "$other")")"
    done
  else
    bad "CORE_PORT in service.env must be a port from 1024 to 65535"
  fi
fi
[ ! -f "$bundle/modules.yaml" ] || grep -Eq '^modules:' "$bundle/modules.yaml" || bad "modules.yaml has no 'modules:' section"
if [ -f "$bundle/public-config.json" ] && python3 -c 'import json' >/dev/null 2>&1; then  # skipped where python3 is absent or a stub
  python3 -m json.tool "$bundle/public-config.json" >/dev/null 2>&1 || bad "public-config.json is not valid JSON"
fi
if [ "$dry" -eq 0 ]; then
  command -v python3 >/dev/null 2>&1 || bad "python3 is not installed (3.12 or newer is required)"
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null || bad "python3 3.12 or newer is required (python3-venv too: apt install python3-venv)"
  command -v systemctl >/dev/null 2>&1 || bad "systemctl not found: this installer is for a systemd VM"
  command -v runuser >/dev/null 2>&1 || bad "runuser not found (util-linux): it converts stored files as the client's service user"
fi

if [ "$errors" -gt 0 ]; then
  echo "$errors problem(s) found in $bundle. Nothing was changed." >&2
  exit 1
fi

# ---------------------------------------------------------------- 2. act
run() { if [ "$dry" -eq 1 ]; then printf '+ %s\n' "$*"; else "$@"; fi; }
run_sh() { if [ "$dry" -eq 1 ]; then printf '+ %s\n' "$1"; else sh -c "$1"; fi; }
step() { printf '\n== %s\n' "$*"; }
warnings=0
warn() { echo "WARNING: $*" >&2; warnings=$((warnings + 1)); }

user=lipiparse-$client
cfg=$ETC/$client
[ "$dry" -eq 0 ] || echo "DRY RUN: validation passed for '$client'; the actions below are only printed."

ensure_user() {
  if id "$1" >/dev/null 2>&1; then echo "user $1 exists"
  else run useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$1"; fi
}
step "users (unprivileged, no login): lipiparse runs the shared modules, $user runs this client's core and worker"
ensure_user lipiparse
ensure_user "$user"

step "stop this client's retention timer, core and worker (before the code changes: a crashing old core must not restart on new code and unconverted files)"
# Nothing may write or delete files from here until they are converted. The services stay stopped until the final step,
# so any failure after this point leaves this client DOWN (deploy/RUNBOOK.md, 'File encryption key'). Nothing to stop
# on a first install: the unit files do not exist yet.
if [ "$dry" -eq 1 ] || { [ -f "$UNITS/lipiparse-core@.service" ] && [ -f "$UNITS/lipiparse-retention@.timer" ]; }; then
  run systemctl stop "lipiparse-retention@$client.timer" "lipiparse-retention@$client.service" "lipiparse-core@$client.service" "lipiparse-worker@$client.service" \
    || die "could not stop the services of '$client'; nothing was changed"
fi

step "code to $PREFIX/backend (root-owned; replaced as a whole on every run)"
run install -d -m 755 "$PREFIX"
run rm -rf "$PREFIX/backend.new"
run install -d -m 755 "$PREFIX/backend.new"
run_sh "tar -C '$repo/backend' --exclude=.venv --exclude=__pycache__ --exclude=.pytest_cache --exclude=data -cf - . | tar -C '$PREFIX/backend.new' -xf -"
run chown -R root:root "$PREFIX/backend.new"
run chmod -R u=rwX,go=rX "$PREFIX/backend.new"
run_sh "[ ! -d '$PREFIX/backend' ] || mv '$PREFIX/backend' '$PREFIX/backend.old'; mv '$PREFIX/backend.new' '$PREFIX/backend'; rm -rf '$PREFIX/backend.old'"

step "venv with the pinned requirements (public index $PIP_INDEX): the core and every module"
reqs="-r $PREFIX/backend/requirements.txt"
for r in "$repo"/backend/modules/*/requirements.txt; do
  m=$(basename "$(dirname "$r")")
  [ "$m" = _template ] || reqs="$reqs -r $PREFIX/backend/modules/$m/requirements.txt"
done
if [ ! -x "$PREFIX/venv/bin/python" ]; then run python3 -m venv "$PREFIX/venv"; fi
# $reqs is a list of arguments on purpose
run "$PREFIX/venv/bin/python" -m pip install --disable-pip-version-check --index-url "$PIP_INDEX" $reqs
run "$PREFIX/venv/bin/python" -m compileall -q "$PREFIX/backend"

step "config to $cfg (640 root:$user; secrets/ 600, owned by $user) and data to $VAR"
run install -d -m 755 "$ETC" "$VAR"
run install -d -m 750 -o root -g "$user" "$cfg"
for f in core.env service.env modules.yaml public-config.json; do
  run install -m 640 -o root -g "$user" "$bundle/$f" "$cfg/$f"
done
if [ -d "$bundle/secrets" ]; then
  run install -d -m 700 -o "$user" -g "$user" "$cfg/secrets"
  for s in "$bundle"/secrets/*; do
    [ -f "$s" ] && run install -m 600 -o "$user" -g "$user" "$s" "$cfg/secrets/$(basename "$s")"
  done
fi
run install -d -m 750 -o "$user" -g "$user" "$VAR/$client" "$VAR/$client/files"
run install -d -m 750 -o lipiparse -g lipiparse "$VAR/modules"
run install -d -m 755 "$TESSDATA"

step "OCR traineddata (OCR_TESSDATA=$TESSDATA)"
seeded=1
for l in eng hin guj; do [ -f "$TESSDATA/$l.traineddata" ] || seeded=0; done
if [ "$seeded" -eq 1 ]; then
  echo "eng, hin and guj traineddata are present in $TESSDATA"
else
  cat <<EOF
>>> OPERATOR STEP (not done by this script, on purpose): put eng.traineddata, hin.traineddata and guj.traineddata in
>>> $TESSDATA, then restart the OCR module. Nothing is downloaded here because no pinned, checksummed source is
>>> fixed in this repo. Copy the files you benchmarked with and verify their sha256: deploy/RUNBOOK.md, step 6.
>>> Until then lipiparse-module@ocr_liteparse refuses to start (AssertPathExists), and uploads fail with module_unavailable.
EOF
fi

step "systemd units"
for u in lipiparse-core@.service lipiparse-worker@.service lipiparse-module@.service lipiparse-retention@.service lipiparse-retention@.timer \
         lipiparse-backup@.service lipiparse-backup@.timer; do
  run install -m 644 -o root -g root "$here/$u" "$UNITS/$u"
done
# The backup and restore scripts the backup unit runs (root-owned; they read secrets as root): deploy/RUNBOOK.md, 'Backups and restore'
run install -d -m 755 -o root -g root "$PREFIX/bin"
run install -m 755 -o root -g root "$here/backup_client.sh" "$PREFIX/bin/lipiparse-backup"
run install -m 755 -o root -g root "$here/restore_client.sh" "$PREFIX/bin/lipiparse-restore"
run install -d -m 700 -o root -g root /var/backups/lipiparse
known_ports=""
used=""
for conf in "$here"/modules/*.conf; do
  m=$(basename "$conf" .conf)
  p=$(sed -n 's/.*PORT=\([0-9][0-9]*\).*/\1/p' "$conf" | head -n 1)
  known_ports="$known_ports $p"
  run install -d -m 755 -o root -g root "$UNITS/lipiparse-module@$m.service.d"
  run install -m 644 -o root -g root "$conf" "$UNITS/lipiparse-module@$m.service.d/10-module.conf"
  # a module is started for this client only if its modules.yaml points at it
  if grep -v '^[[:space:]]*#' "$bundle/modules.yaml" | grep -Eq "127\.0\.0\.1:$p([^0-9]|\$)"; then used="$used $m"; fi
done
for p in $(grep -v '^[[:space:]]*#' "$bundle/modules.yaml" | grep -Eo '127\.0\.0\.1:[0-9]+' | cut -d: -f2 | sort -u); do
  case " $known_ports " in
    *" $p "*) ;;
    *) echo "NOTE: modules.yaml uses 127.0.0.1:$p, which no shipped module serves: whatever listens there is yours to run" ;;
  esac
done
run systemctl daemon-reload

step "encrypt stored files: convert files written before encryption, as $user (the services are stopped)"
# Any failure stops the install here, so the NEW core and worker are never started on a half-converted folder.
# env -i: a FILE_KEY or DATA_DIR exported in root's shell must not override core.env. umask 077 and the service user
# keep every file private to $user, as in the units.
run runuser -u "$user" -- env -i PATH=/usr/local/bin:/usr/bin:/bin CORE_ENV="$cfg/core.env" DATA_DIR="$VAR/$client" PYTHONDONTWRITEBYTECODE=1 sh -c "umask 077 && cd $PREFIX/backend && $PREFIX/venv/bin/python -m core.encrypt_files" \
  || die "stored files were not all converted (see FAILED lines above). The retention timer, core and worker of '$client' are STOPPED (and still enabled: systemctl disable them until this is fixed) and the new code is already installed. Fix or remove the files named, then re-run this script: deploy/RUNBOOK.md, 'File encryption key'"

step "encrypt the database: re-key core.db to the first FILE_KEY key, as $user (the services are stopped; a no-op when there is no database or it is current)"
run runuser -u "$user" -- env -i PATH=/usr/local/bin:/usr/bin:/bin CORE_ENV="$cfg/core.env" DATA_DIR="$VAR/$client" PYTHONDONTWRITEBYTECODE=1 sh -c "umask 077 && cd $PREFIX/backend && $PREFIX/venv/bin/python -m core.rekey_db" \
  || die "core.db could not be opened with FILE_KEY (see the message above); the retention timer, core and worker of '$client' are STOPPED (and still enabled: systemctl disable them until this is fixed) and the new code is already installed. Put the right FILE_KEY back in core.env (deploy/RUNBOOK.md, 'File encryption key'), then re-run this script"

step "enable and (re)start: modules first, then this client's core and worker; retention timer daily"
for m in $used; do
  run systemctl enable "lipiparse-module@$m.service"
  run systemctl restart "lipiparse-module@$m.service" || warn "lipiparse-module@$m did not start: journalctl -u lipiparse-module@$m"
done
run systemctl enable "lipiparse-core@$client.service" "lipiparse-worker@$client.service" "lipiparse-retention@$client.timer"
run systemctl restart "lipiparse-core@$client.service" || warn "lipiparse-core@$client did not start: journalctl -u lipiparse-core@$client"
run systemctl restart "lipiparse-worker@$client.service" || warn "lipiparse-worker@$client did not start: journalctl -u lipiparse-worker@$client"
run systemctl start "lipiparse-retention@$client.timer"
run systemctl enable "lipiparse-backup@$client.timer"
run systemctl start "lipiparse-backup@$client.timer"
if [ "$dry" -eq 0 ] && [ ! -s "$ETC/backup.pass" ]; then
  warn "no backup passphrase at $ETC/backup.pass: the nightly backup will FAIL until you create it (RUNBOOK, 'Backups and restore') and copy it into your password manager"
fi

step "done"
if [ "$dry" -eq 1 ]; then
  echo "Dry run only: nothing was changed."
else
  echo "Installed '$client' with $warnings warning(s). Check:  curl -s http://127.0.0.1:$port/status"
fi
echo "Not done by this script: the Caddy site block for this client (deploy/Caddyfile, port $port) and the OCR traineddata above."
