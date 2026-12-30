#!/bin/sh
# Encrypted backup of one client: a consistent copy of core.db (still SQLCipher-encrypted), the stored files, the policy
# databases and the non-secret config, as ONE archive encrypted with a passphrase.
#
#   sudo sh deploy/backup_client.sh [--out DIR] [--keep DAYS] [--passfile FILE] <client-id>
#
# Run nightly by lipiparse-backup@<client>.timer (installed by install_client.sh). Restore: deploy/restore_client.sh.
# Layout and reasons: deploy/RUNBOOK.md, "Backups and restore".
#
# What is NOT in the archive, on purpose: FILE_KEY and DRIVE_TOKEN_KEY (core.env stays out; a backup holding the data and
# its keys protects nothing; keep both in a password manager) and the passphrase below.
#
# The passphrase is read from a file (default /etc/lipiparse/backup.pass, root only, chmod 600). It must not live in the
# backup folder. Create it once:  head -c 32 /dev/urandom | base64 > /etc/lipiparse/backup.pass; chmod 600 ...
# then copy it into the same vault as FILE_KEY. Without it no backup can be read.
#
# Settings (environment or options): BACKUP_DIR (--out, default /var/backups/lipiparse; a folder per client inside),
# BACKUP_KEEP_DAYS (--keep, default 14), BACKUP_PASSFILE (--passfile). Paths for tests: LIPIPARSE_ETC, LIPIPARSE_VAR,
# LIPIPARSE_PREFIX, LIPIPARSE_PYTHON, LIPIPARSE_BACKEND.
set -eu
umask 077

ETC=${LIPIPARSE_ETC:-/etc/lipiparse}
VAR=${LIPIPARSE_VAR:-/var/lib/lipiparse}
PREFIX=${LIPIPARSE_PREFIX:-/opt/lipiparse}
PYTHON=${LIPIPARSE_PYTHON:-$PREFIX/venv/bin/python}
BACKEND=${LIPIPARSE_BACKEND:-$PREFIX/backend}
OUT=${BACKUP_DIR:-/var/backups/lipiparse}
KEEP=${BACKUP_KEEP_DAYS:-14}
PASSFILE=${BACKUP_PASSFILE:-$ETC/backup.pass}

usage() { echo "usage: $0 [--out DIR] [--keep DAYS] [--passfile FILE] <client-id>" >&2; exit 2; }
die() { echo "ERROR: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case $1 in
    --out) [ $# -ge 2 ] || usage; OUT=$2; shift 2 ;;
    --keep) [ $# -ge 2 ] || usage; KEEP=$2; shift 2 ;;
    --passfile) [ $# -ge 2 ] || usage; PASSFILE=$2; shift 2 ;;
    -h|--help) usage ;;
    -*) echo "unknown option: $1" >&2; usage ;;
    *) break ;;
  esac
done
[ $# -eq 1 ] || usage
client=$1
printf '%s' "$client" | grep -Eq '^[a-z][a-z0-9-]{0,19}$' || die "client id '$client' must be 1 to 20 characters: lowercase letters, digits, '-', starting with a letter"
printf '%s' "$KEEP" | grep -Eq '^[1-9][0-9]*$' || die "--keep must be a whole number of days, at least 1"
for tool in openssl tar gzip sha256sum mktemp find; do
  command -v "$tool" >/dev/null 2>&1 || die "$tool is not installed"
done

cfg=$ETC/$client
data=$VAR/$client
user=lipiparse-$client
[ -f "$cfg/core.env" ] || die "$cfg/core.env not found: is '$client' installed on this machine?"
[ -f "$data/core.db" ] || die "$data/core.db not found: nothing to back up yet"
[ -d "$BACKEND/core" ] || die "$BACKEND/core not found (LIPIPARSE_PREFIX / LIPIPARSE_BACKEND)"
[ -f "$PASSFILE" ] || die "passphrase file $PASSFILE not found. Create it (see the top of this script) and copy it into your password manager"
[ -s "$PASSFILE" ] || die "passphrase file $PASSFILE is empty"
[ -z "$(find "$PASSFILE" -maxdepth 0 -perm /077 2>/dev/null)" ] || die "passphrase file $PASSFILE is readable by other users: chmod 600 $PASSFILE"
dest=$OUT/$client
case $PASSFILE in "$OUT"/*) die "the passphrase file must not be inside the backup folder ($OUT)" ;; esac

# as_user USER COMMAND...: as the client's service user when we are root (it owns core.db and its WAL; a root-created -wal
# or -shm file would lock the service out), otherwise as ourselves.
as_user() {
  u=$1; shift
  if [ "$(id -u)" -eq 0 ] && command -v runuser >/dev/null 2>&1; then
    runuser -u "$u" -- env -i PATH=/usr/local/bin:/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 CORE_ENV="$cfg/core.env" DATA_DIR="$data" "$@"
  else
    env PYTHONDONTWRITEBYTECODE=1 CORE_ENV="$cfg/core.env" DATA_DIR="$data" "$@"
  fi
}

install -d -m 700 "$dest" 2>/dev/null || { mkdir -p "$dest" && chmod 700 "$dest"; }
helpers=$(mktemp -d)
work=$(mktemp -d "$dest/.work.XXXXXX")
cleanup() { rm -rf "$helpers" "$work"; }
trap cleanup EXIT
trap 'exit 1' INT TERM HUP
chmod 711 "$helpers"
mkdir "$helpers/core" "$helpers/mod"
if [ "$(id -u)" -eq 0 ]; then
  chown "$user" "$helpers/core"
  chown lipiparse "$helpers/mod" 2>/dev/null || true
fi

stamp=$(date -u +%Y%m%dT%H%M%SZ)
cd "$BACKEND"

echo "== consistent database copies (online backup API; the core and worker keep running)"
as_user "$user" "$PYTHON" -m core.backup_db core "$helpers/core"
as_user lipiparse "$PYTHON" -m core.backup_db sqlite "$helpers/mod" "$VAR/modules/policy_demo.db" "$VAR/modules/policy_plans.db"

pack=$work/pack
mkdir "$pack" "$pack/config"
cp "$helpers/core/core.db" "$pack/core.db"
if ls "$helpers/mod"/*.db >/dev/null 2>&1; then
  mkdir "$pack/modules"
  cp "$helpers/mod"/*.db "$pack/modules/"
fi
for f in modules.yaml public-config.json service.env; do  # never core.env, never secrets/
  if [ -f "$cfg/$f" ]; then cp "$cfg/$f" "$pack/config/$f"; fi
done
{
  echo "lipiparse-backup 1"
  echo "client=$client"
  echo "created=$stamp"
  echo "host=$(uname -n)"
  echo "contents=core.db files modules config"
  echo "not-included=FILE_KEY DRIVE_TOKEN_KEY core.env backup passphrase"
} > "$pack/MANIFEST"

# The database was copied first, then the files: a job row never points at a file the archive lacks (the other order could).
# A file written in between is simply not listed in the copy, and a file deleted meanwhile may be reported as changed.
echo "== archive"
members="MANIFEST core.db config"
[ ! -d "$pack/modules" ] || members="$members modules"
rc=0
if [ -d "$data/files" ]; then
  # shellcheck disable=SC2086  # a list of names on purpose
  tar -czf "$work/backup.tar.gz" -C "$pack" $members -C "$data" files || rc=$?
else
  # shellcheck disable=SC2086
  tar -czf "$work/backup.tar.gz" -C "$pack" $members || rc=$?
fi
[ "$rc" -le 1 ] || die "tar failed (exit $rc)"  # 1 = a live file changed while it was read: the copy is still usable

name=lipiparse-$client-$stamp.tar.gz.enc
echo "== encrypt (AES-256-CBC, PBKDF2, passphrase from $PASSFILE)"
openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass "file:$PASSFILE" -in "$work/backup.tar.gz" -out "$dest/$name.partial"
# Read it back before it counts: decrypt and list the whole archive.
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass "file:$PASSFILE" -in "$dest/$name.partial" | tar -tzf - >/dev/null \
  || { rm -f "$dest/$name.partial"; die "the encrypted archive did not read back; nothing was kept"; }
mv "$dest/$name.partial" "$dest/$name"
(cd "$dest" && sha256sum "$name" > "$name.sha256")

removed=$(find "$dest" -maxdepth 1 -type f -name 'lipiparse-*.tar.gz.enc*' -mtime +"$KEEP" -print -exec rm -f {} + | wc -l)

echo "== done"
echo "archive:  $dest/$name"
echo "size:     $(wc -c < "$dest/$name") bytes"
echo "sha256:   $(cut -d' ' -f1 "$dest/$name.sha256")"
echo "removed:  $removed file(s) older than $KEEP days"
echo "Not done by this script: copy $dest/$name and its .sha256 off this VM (RUNBOOK, 'Backups and restore'), and keep FILE_KEY and the passphrase in your password manager."
