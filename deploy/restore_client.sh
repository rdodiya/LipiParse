#!/bin/sh
# Restore one client from an archive made by backup_client.sh: verify the checksum, decrypt into a staging folder, check
# that FILE_KEY opens the database copy, then put core.db and the files in place.
#
#   sudo sh deploy/restore_client.sh [options] <client-id> <archive.tar.gz.enc>
#
#   --stage-only       stop after the checks: leave everything in the staging folder, touch nothing live
#   --force            go on although the client's core, worker or retention is running (do not: see below)
#   --with-modules     also restore the policy databases (policy_demo.db, policy_plans.db). They are shared by every client
#                      on the VM, so they are only unpacked into staging unless you ask
#   --passfile FILE    the backup passphrase file (default /etc/lipiparse/backup.pass)
#   --stage DIR        the staging folder (default <data root>/restore-<client>-<time>)
#
# Needs the client's core.env with the SAME FILE_KEY list that was in use when the backup was made (it is not in the
# archive). The archive's `.sha256` must sit beside it. Without --force it refuses to touch a client whose services are
# running: a running core keeps the old database open and would write over the restored one. Stop them first:
#   sudo systemctl stop lipiparse-retention@<id>.timer lipiparse-retention@<id>.service lipiparse-core@<id> lipiparse-worker@<id>
# Replaced files are not deleted: core.db becomes core.db.pre-restore-<time> and files/ becomes files.pre-restore-<time>
# beside it. Delete them yourself once the restore is checked. Config is never restored: it is unpacked into staging
# (config/) for you to compare with /etc/lipiparse/<id>/.
set -eu
umask 077

ETC=${LIPIPARSE_ETC:-/etc/lipiparse}
VAR=${LIPIPARSE_VAR:-/var/lib/lipiparse}
PREFIX=${LIPIPARSE_PREFIX:-/opt/lipiparse}
PYTHON=${LIPIPARSE_PYTHON:-$PREFIX/venv/bin/python}
BACKEND=${LIPIPARSE_BACKEND:-$PREFIX/backend}
PASSFILE=${BACKUP_PASSFILE:-$ETC/backup.pass}

usage() { echo "usage: $0 [--stage-only] [--force] [--with-modules] [--passfile FILE] [--stage DIR] <client-id> <archive.tar.gz.enc>" >&2; exit 2; }
die() { echo "ERROR: $*" >&2; exit 1; }

force=0; stage_only=0; with_modules=0; stage=""
while [ $# -gt 0 ]; do
  case $1 in
    --force) force=1; shift ;;
    --stage-only) stage_only=1; shift ;;
    --with-modules) with_modules=1; shift ;;
    --passfile) [ $# -ge 2 ] || usage; PASSFILE=$2; shift 2 ;;
    --stage) [ $# -ge 2 ] || usage; stage=$2; shift 2 ;;
    -h|--help) usage ;;
    -*) echo "unknown option: $1" >&2; usage ;;
    *) break ;;
  esac
done
[ $# -eq 2 ] || usage
client=$1
archive=$2
printf '%s' "$client" | grep -Eq '^[a-z][a-z0-9-]{0,19}$' || die "client id '$client' must be 1 to 20 characters: lowercase letters, digits, '-', starting with a letter"
for tool in openssl tar gzip sha256sum mktemp; do
  command -v "$tool" >/dev/null 2>&1 || die "$tool is not installed"
done

cfg=$ETC/$client
data=$VAR/$client
user=lipiparse-$client
is_root=0; [ "$(id -u)" -ne 0 ] || is_root=1

[ -f "$archive" ] || die "archive not found: $archive"
[ -f "$archive.sha256" ] || die "$archive.sha256 not found: it must sit beside the archive (copy both)"
[ -f "$cfg/core.env" ] || die "$cfg/core.env not found: install the client first (deploy/install_client.sh) and put the FILE_KEY list of the backup in its core.env"
[ -f "$PASSFILE" ] && [ -s "$PASSFILE" ] || die "passphrase file $PASSFILE not found or empty"
[ -d "$BACKEND/core" ] || die "$BACKEND/core not found (LIPIPARSE_PREFIX / LIPIPARSE_BACKEND)"
if [ "$stage_only" -eq 0 ] && [ "$is_root" -eq 1 ]; then
  id "$user" >/dev/null 2>&1 || die "user $user does not exist: run deploy/install_client.sh for '$client' first (it creates the user and folders)"
fi

if [ "$stage_only" -eq 0 ] && command -v systemctl >/dev/null 2>&1; then
  running=""
  for u in "lipiparse-core@$client.service" "lipiparse-worker@$client.service" "lipiparse-retention@$client.service"; do
    if systemctl is-active --quiet "$u" 2>/dev/null; then running="$running $u"; fi
  done
  if [ -n "$running" ] && [ "$force" -eq 0 ]; then
    die "still running:$running. Stop them first (sudo systemctl stop lipiparse-retention@$client.timer lipiparse-retention@$client.service lipiparse-core@$client lipiparse-worker@$client), or pass --force knowing a running core will overwrite the restored database"
  fi
  [ -z "$running" ] || echo "WARNING: going on with:$running running (--force)" >&2
fi

echo "== checksum"
(cd "$(dirname "$archive")" && printf '%s  %s\n' "$(cut -d' ' -f1 "$(basename "$archive").sha256")" "$(basename "$archive")" | sha256sum -c -) || die "checksum mismatch: the archive is damaged or was changed; nothing was restored"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
if [ -z "$stage" ]; then
  mkdir -p "$VAR"
  stage=$(mktemp -d "$VAR/restore-$client-$stamp-XXXXXX")
else
  [ ! -e "$stage" ] || die "staging folder $stage already exists"
  mkdir -p "$stage"
fi
chmod 700 "$stage"
keep_stage=0
cleanup() { [ "$keep_stage" -eq 1 ] || rm -rf "$stage"; }
trap cleanup EXIT
trap 'exit 1' INT TERM HUP

echo "== decrypt into $stage"
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass "file:$PASSFILE" -in "$archive" -out "$stage/backup.tar.gz" 2>/dev/null \
  || die "could not decrypt $archive: wrong passphrase or a damaged file"
tar -xzf "$stage/backup.tar.gz" -C "$stage" --no-same-owner || die "the decrypted archive is not readable"
rm -f "$stage/backup.tar.gz"
[ -f "$stage/MANIFEST" ] && [ -f "$stage/core.db" ] || die "the archive has no MANIFEST and core.db: not a LipiParse backup"
grep -qx "client=$client" "$stage/MANIFEST" || die "this archive is for another client ($(grep '^client=' "$stage/MANIFEST")), not '$client'"

echo "== check that FILE_KEY in $cfg/core.env opens the copy"
(cd "$BACKEND" && env PYTHONDONTWRITEBYTECODE=1 CORE_ENV="$cfg/core.env" DATA_DIR="$data" "$PYTHON" -m core.backup_db verify "$stage/core.db") \
  || die "the FILE_KEY in $cfg/core.env does not open this backup (it needs the key list in use when the backup was made); nothing was restored"

if [ "$stage_only" -eq 1 ]; then
  keep_stage=1
  echo "Staged and verified, nothing live was touched: $stage"
  exit 0
fi

echo "== put in place ($data)"
mkdir -p "$data"
pre_stamp=$stamp
if [ -n "$(find "$data" "$VAR/modules" -maxdepth 1 -name "*.pre-restore-$pre_stamp" 2>/dev/null)" ]; then
  n=2
  while [ -n "$(find "$data" "$VAR/modules" -maxdepth 1 -name "*.pre-restore-$stamp-$n" 2>/dev/null)" ]; do
    n=$((n + 1))
  done
  pre_stamp=$stamp-$n
fi
for f in core.db core.db-wal core.db-shm; do  # a stale WAL beside a restored database would be replayed into it
  if [ -e "$data/$f" ]; then mv "$data/$f" "$data/$f.pre-restore-$pre_stamp"; fi
done
cp "$stage/core.db" "$data/core.db"
if [ -d "$data/files" ]; then mv "$data/files" "$data/files.pre-restore-$pre_stamp"; fi
if [ -d "$stage/files" ]; then mv "$stage/files" "$data/files"; else mkdir "$data/files"; fi
if [ "$is_root" -eq 1 ]; then
  chown "$user:$user" "$data" "$data/core.db"
  chown -R "$user:$user" "$data/files"
fi

if [ -d "$stage/modules" ]; then
  if [ "$with_modules" -eq 1 ]; then
    mkdir -p "$VAR/modules"
    for db in "$stage"/modules/*.db; do
      n=$(basename "$db")
      for f in "$n" "$n-wal" "$n-shm"; do
        if [ -e "$VAR/modules/$f" ]; then mv "$VAR/modules/$f" "$VAR/modules/$f.pre-restore-$pre_stamp"; fi
      done
      cp "$db" "$VAR/modules/$n"
      if [ "$is_root" -eq 1 ]; then chown lipiparse:lipiparse "$VAR/modules/$n"; fi
    done
    echo "policy databases restored"
  else
    echo "policy databases left in $stage/modules (shared by every client on this VM; restore with --with-modules)"
  fi
fi

keep_stage=1
echo "== done"
echo "Restored core.db and files into $data. Config was NOT touched: compare $stage/config with $cfg."
echo "Replaced files were kept as *.pre-restore-$pre_stamp beside the originals; delete them once the restore is checked."
echo "Delete the staging folder when finished: rm -rf $stage"
echo "Then start the client:  sudo systemctl start lipiparse-core@$client lipiparse-worker@$client lipiparse-retention@$client.timer"
echo "Check: curl -s http://127.0.0.1:<CORE_PORT>/status, then open History and an old job's file."
