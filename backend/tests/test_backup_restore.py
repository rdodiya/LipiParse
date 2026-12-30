"""Encrypted backup and restore (deploy/backup_client.sh, deploy/restore_client.sh, core/backup_db.py).

The Python part runs everywhere. The scripts need a POSIX `sh` with openssl, tar, gzip and sha256sum (Ubuntu; Git for Windows
has them): without one those tests are skipped. What no test can show: the systemd units, `runuser` to the service users,
and root-only file ownership: try them once on the VM (deploy/RUNBOOK.md, "Backups and restore").
"""
import os
import shutil
import stat
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
import sqlcipher3

from core.backup_db import backup_core, backup_sqlite, verify
from core.store import DatabaseKeyError, Store, connect, db_keys
from tests.keys import FILE_KEY, OTHER_KEY

BACKEND = Path(__file__).resolve().parent.parent
DEPLOY = BACKEND.parent / "deploy"
CLIENT = "acme"
DRIVE_KEY = "DRIVE-TOKEN-KEY-MARKER-0123456789abcdefghij="
PASSPHRASE = "correct horse battery staple, with a marker: P4SS-MARKER"
ORIGINAL = b"%PDF-1.4 original upload bytes SECRET-BODY"


def posix(p: Path) -> str:
    """A path as MSYS `sh` wants it (`/c/Users/...`); unchanged on Linux and macOS."""
    s = p.resolve().as_posix()
    return f"/{s[0].lower()}{s[2:]}" if os.name == "nt" and s[1:2] == ":" else s


def find_sh() -> tuple[str, list[str]] | None:
    """(sh, extra PATH folders). On Windows: Git for Windows' sh and its tools."""
    if os.name != "nt":
        return (shutil.which("sh"), []) if shutil.which("sh") and shutil.which("openssl") else None
    for root in (r"C:\Program Files\Git", r"C:\Program Files (x86)\Git"):
        sh = Path(root) / "usr" / "bin" / "sh.exe"
        if sh.is_file():
            return str(sh), [str(Path(root) / "usr" / "bin"), str(Path(root) / "mingw64" / "bin")]
    return None


SH = find_sh()
needs_sh = pytest.mark.skipif(SH is None, reason="needs a POSIX sh with openssl, tar and sha256sum")


@pytest.fixture
def vm(tmp_path):
    """A miniature VM: /etc/lipiparse, /var/lib/lipiparse (with a real encrypted core.db, one job and its file) and the
    passphrase file."""
    etc, var = tmp_path / "etc", tmp_path / "var"
    (etc / CLIENT).mkdir(parents=True)
    (var / CLIENT).mkdir(parents=True)
    (var / "modules").mkdir()
    (etc / CLIENT / "core.env").write_text(f"CORS_ORIGIN=https://site.example\nFILE_KEY={FILE_KEY}\nDRIVE_TOKEN_KEY={DRIVE_KEY}\n", "utf-8")
    for f in ("modules.yaml", "public-config.json", "service.env"):
        (etc / CLIENT / f).write_text(f"{f} contents\n", "utf-8")
    store = Store(str(var / CLIENT / "core.db"), str(var / CLIENT / "files"), file_key=FILE_KEY)
    job = store.create_job(CLIENT, "u1", "SECRET-NAME.pdf", ORIGINAL, content_type="application/pdf")
    with closing(sqlcipher3.connect(str(var / "modules" / "policy_demo.db"), isolation_level=None)) as db:  # a plain policy file
        db.execute("CREATE TABLE scans (who TEXT)")
        db.execute("INSERT INTO scans VALUES ('u1')")
    (etc / "backup.pass").write_text(PASSPHRASE + "\n", "utf-8")
    (etc / "backup.pass").chmod(0o600)
    return type("VM", (), {"etc": etc, "var": var, "root": tmp_path, "store": store, "job": job, "backups": tmp_path / "backups"})


def run(script: str, *args, vm, env_extra=None, path_first: Path | None = None) -> subprocess.CompletedProcess:
    sh, tool_dirs = SH
    env = {**os.environ, "LIPIPARSE_ETC": posix(vm.etc), "LIPIPARSE_VAR": posix(vm.var), "LIPIPARSE_BACKEND": posix(BACKEND),
           "LIPIPARSE_PYTHON": posix(Path(sys.executable)), "BACKUP_DIR": posix(vm.backups), "PYTHONUTF8": "1", **(env_extra or {})}
    dirs = ([str(path_first)] if path_first else []) + tool_dirs + [env.get("PATH", "")]
    env["PATH"] = os.pathsep.join(dirs)
    return subprocess.run([sh, posix(DEPLOY / script), *args], env=env, capture_output=True, text=True, timeout=300)


def backup(vm, *args, **kw) -> Path:
    r = run("backup_client.sh", *args, CLIENT, vm=vm, **kw)
    assert r.returncode == 0, r.stdout + r.stderr
    (archive,) = sorted((vm.backups / CLIENT).glob("*.tar.gz.enc"))
    return archive


# ---- the Python part: a consistent copy of a live encrypted database

def test_core_copy_of_a_live_wal_database_opens_with_the_key(tmp_path):
    store = Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)
    job = store.create_job("t", "u", "SECRET-NAME.pdf", b"x")
    out = tmp_path / "out"
    out.mkdir()
    with store._db() as held:  # a connection stays open: core.db-wal exists, as on a running core
        held.execute("SELECT count(*) FROM sqlite_master").fetchone()
        assert (tmp_path / "core.db-wal").exists()
        copy = backup_core(str(tmp_path / "core.db"), FILE_KEY, str(out))
    assert [p.name for p in out.iterdir()] == ["core.db"]  # one self-contained file, no -wal or -shm
    assert verify(str(copy), FILE_KEY) > 5
    with closing(connect(str(copy), db_keys(FILE_KEY)[0])) as db:
        assert db.execute("SELECT name FROM jobs WHERE id = ?", (job.id,)).fetchone()[0] == "SECRET-NAME.pdf"
    assert b"SECRET-NAME.pdf" not in copy.read_bytes() and not copy.read_bytes().startswith(b"SQLite format 3")  # still encrypted


def test_copy_needs_the_key_and_a_wrong_key_is_refused(tmp_path):
    Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(DatabaseKeyError):
        backup_core(str(tmp_path / "core.db"), OTHER_KEY, str(out))
    with pytest.raises(FileNotFoundError):
        backup_core(str(tmp_path / "missing.db"), FILE_KEY, str(out))
    copy = backup_core(str(tmp_path / "core.db"), FILE_KEY, str(out))
    with pytest.raises(DatabaseKeyError):
        verify(str(copy), OTHER_KEY)


def test_a_database_under_an_older_key_is_copied_after_a_rotation(tmp_path):
    Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=OTHER_KEY)
    out = tmp_path / "out"
    out.mkdir()
    copy = backup_core(str(tmp_path / "core.db"), f"{FILE_KEY},{OTHER_KEY}", str(out))  # new key first, old one still opens it
    assert verify(str(copy), OTHER_KEY) > 5


def test_policy_databases_are_copied_and_missing_ones_skipped(tmp_path):
    src = tmp_path / "policy_demo.db"
    with closing(sqlcipher3.connect(str(src), isolation_level=None)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE scans (who TEXT)")
        db.execute("INSERT INTO scans VALUES ('u1')")
        out = tmp_path / "out"
        out.mkdir()
        copied = backup_sqlite([str(src), str(tmp_path / "policy_plans.db")], str(out))
    assert [p.name for p in copied] == ["policy_demo.db"] and [p.name for p in out.iterdir()] == ["policy_demo.db"]
    with closing(sqlcipher3.connect(str(out / "policy_demo.db"))) as db:
        assert db.execute("SELECT who FROM scans").fetchall() == [("u1",)]


# ---- the scripts, end to end

@needs_sh
def test_backup_restore_round_trip(vm):
    archive = backup(vm)
    assert archive.with_name(archive.name + ".sha256").read_text().split()[1].lstrip("*") == archive.name
    raw = archive.read_bytes()
    assert raw.startswith(b"Salted__") and b"SECRET-NAME.pdf" not in raw and ORIGINAL not in raw  # encrypted, not just compressed

    # a fresh machine: the same core.env (the key comes from the vault, not from the backup), an empty data folder
    fresh = vm.root / "fresh-var"
    r = run("restore_client.sh", CLIENT, str(archive), vm=vm, env_extra={"LIPIPARSE_VAR": posix(fresh)})
    assert r.returncode == 0, r.stdout + r.stderr

    restored = Store(str(fresh / CLIENT / "core.db"), str(fresh / CLIENT / "files"), file_key=FILE_KEY)
    job = restored.get_job(CLIENT, vm.job.id)
    assert (job.name, job.user_id, job.created_at, job.status) == (vm.job.name, "u1", vm.job.created_at, "queued")
    assert restored.read_file(CLIENT, vm.job.id) == ORIGINAL  # the stored file came back, and decrypts
    assert restored.list_jobs(CLIENT) == vm.store.list_jobs(CLIENT)


@needs_sh
def test_the_archive_holds_no_keys_and_no_core_env(vm):
    archive = backup(vm)
    r = run("restore_client.sh", "--stage-only", "--stage", posix(vm.root / "stage"), CLIENT, str(archive), vm=vm)
    assert r.returncode == 0, r.stdout + r.stderr
    stage = vm.root / "stage"
    names = {p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file()}
    assert {"MANIFEST", "core.db", "config/modules.yaml", "config/public-config.json", "config/service.env",
            "modules/policy_demo.db"} <= names
    assert not any("core.env" in n for n in names)
    assert any(n.startswith("files/") for n in names)
    for p in (stage / n for n in names):
        data = p.read_bytes()
        assert FILE_KEY.encode() not in data and DRIVE_KEY.encode() not in data and PASSPHRASE.encode() not in data, p.name
    assert not (vm.var / ("restore-" + CLIENT)).exists()  # --stage-only touched nothing live
    # and the live files did not change
    assert (vm.var / CLIENT / "core.db").exists()


@needs_sh
def test_backup_does_not_stop_a_running_core_and_copes_with_a_live_wal(vm):
    with vm.store._db() as held:  # a connection stays open, so core.db-wal exists, as on a running core
        held.execute("SELECT count(*) FROM sqlite_master").fetchone()
        assert (vm.var / CLIENT / "core.db-wal").exists()
        archive = backup(vm)
    assert archive.stat().st_size > 0


@needs_sh
def test_restore_refuses_a_running_service_without_force(vm, tmp_path):
    archive = backup(vm)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "systemctl"
    fake.write_text('#!/bin/sh\n[ "$1" = is-active ] && exit 0\nexit 1\n', "utf-8")  # every unit is "active"
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    before = (vm.var / CLIENT / "core.db").read_bytes()
    r = run("restore_client.sh", CLIENT, str(archive), vm=vm, path_first=bin_dir)
    assert r.returncode != 0 and "still running" in r.stderr and "--force" in r.stderr
    assert (vm.var / CLIENT / "core.db").read_bytes() == before  # nothing was touched
    assert not list((vm.var).glob("restore-*"))  # and no staging was left
    r = run("restore_client.sh", "--force", CLIENT, str(archive), vm=vm, path_first=bin_dir)
    assert r.returncode == 0, r.stdout + r.stderr
    assert list((vm.var / CLIENT).glob("core.db.pre-restore-*")) and list((vm.var / CLIENT).glob("files.pre-restore-*"))  # replaced, not deleted


@needs_sh
def test_restore_puts_back_a_lost_job_and_does_not_replay_a_stale_wal(vm):
    archive = backup(vm)
    vm.store.delete_job(CLIENT, vm.job.id)  # the disaster: the job and its file are gone
    assert vm.store.get_job(CLIENT, vm.job.id) is None
    stale = vm.var / CLIENT / "core.db-wal"
    stale.write_bytes(b"stale wal from the damaged database")
    r = run("restore_client.sh", CLIENT, str(archive), vm=vm)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not stale.exists()  # moved aside, never applied to the restored database
    back = Store(str(vm.var / CLIENT / "core.db"), str(vm.var / CLIENT / "files"), file_key=FILE_KEY)
    assert back.get_job(CLIENT, vm.job.id).name == "SECRET-NAME.pdf" and back.read_file(CLIENT, vm.job.id) == ORIGINAL


@needs_sh
def test_policy_databases_only_with_the_flag(vm):
    archive = backup(vm)
    live = vm.var / "modules" / "policy_demo.db"
    live.unlink()
    assert run("restore_client.sh", CLIENT, str(archive), vm=vm).returncode == 0
    assert not live.exists()  # shared by every client on the VM: not restored by default
    assert run("restore_client.sh", "--with-modules", CLIENT, str(archive), vm=vm).returncode == 0
    with closing(sqlcipher3.connect(str(live))) as db:
        assert db.execute("SELECT who FROM scans").fetchall() == [("u1",)]


@needs_sh
def test_two_restores_in_the_same_second_do_not_collide(vm, tmp_path):
    archive = backup(vm)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_date = bin_dir / "date"
    fake_date.write_text('#!/bin/sh\necho "20261230T151323Z"\n', "utf-8")
    fake_date.chmod(fake_date.stat().st_mode | stat.S_IXUSR)
    r1 = run("restore_client.sh", CLIENT, str(archive), vm=vm, path_first=bin_dir)
    assert r1.returncode == 0, r1.stdout + r1.stderr
    r2 = run("restore_client.sh", "--with-modules", CLIENT, str(archive), vm=vm, path_first=bin_dir)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert len(list(vm.var.glob("restore-acme-20261230T151323Z-*"))) == 2
    assert len(list((vm.var / CLIENT).glob("core.db.pre-restore-*"))) == 2
    file_backups = sorted((vm.var / CLIENT).glob("files.pre-restore-*"))
    assert len(file_backups) == 2
    assert not (file_backups[0] / "files").exists()  # second restore did not nest files/ inside the first backup


@needs_sh
def test_restore_refuses_a_damaged_archive_a_wrong_passphrase_and_a_wrong_key(vm):
    archive = backup(vm)
    before = (vm.var / CLIENT / "core.db").read_bytes()

    damaged = vm.root / "damaged.tar.gz.enc"
    data = bytearray(archive.read_bytes())
    data[len(data) // 2] ^= 0xFF
    damaged.write_bytes(bytes(data))
    shutil.copy(archive.with_name(archive.name + ".sha256"), damaged.with_name(damaged.name + ".sha256"))
    r = run("restore_client.sh", CLIENT, str(damaged), vm=vm)
    assert r.returncode != 0 and "checksum" in r.stderr

    (vm.etc / "other.pass").write_text("not the passphrase\n", "utf-8")
    (vm.etc / "other.pass").chmod(0o600)
    r = run("restore_client.sh", "--passfile", posix(vm.etc / "other.pass"), CLIENT, str(archive), vm=vm)
    assert r.returncode != 0 and "decrypt" in r.stderr

    (vm.etc / CLIENT / "core.env").write_text(f"FILE_KEY={OTHER_KEY}\n", "utf-8")  # the wrong key list
    r = run("restore_client.sh", CLIENT, str(archive), vm=vm)
    assert r.returncode != 0 and "FILE_KEY" in r.stderr and OTHER_KEY not in r.stdout + r.stderr
    assert (vm.var / CLIENT / "core.db").read_bytes() == before and not list(vm.var.glob("restore-*"))


@needs_sh
def test_backup_refuses_a_missing_or_open_passphrase_file_or_one_in_the_backup_folder(vm):
    (vm.etc / "backup.pass").unlink()
    r = run("backup_client.sh", CLIENT, vm=vm)
    assert r.returncode != 0 and "passphrase file" in r.stderr
    (vm.etc / "backup.pass").write_text("x\n", "utf-8")
    (vm.etc / "backup.pass").chmod(0o644)
    if os.name != "nt":  # NTFS does not keep unix mode bits
        r = run("backup_client.sh", CLIENT, vm=vm)
        assert r.returncode != 0 and "readable by other users" in r.stderr
    (vm.etc / "backup.pass").chmod(0o600)
    r = run("backup_client.sh", "--passfile", posix(vm.backups / "key"), CLIENT, vm=vm)
    assert r.returncode != 0
    (vm.backups).mkdir()
    (vm.backups / "key").write_text("x\n", "utf-8")
    (vm.backups / "key").chmod(0o600)
    r = run("backup_client.sh", "--passfile", posix(vm.backups / "key"), CLIENT, vm=vm)
    assert r.returncode != 0 and "inside the backup folder" in r.stderr
    assert not list(vm.backups.glob("*/*.enc"))


@needs_sh
def test_old_archives_are_deleted_after_the_keep_days(vm):
    folder = vm.backups / CLIENT
    folder.mkdir(parents=True)
    old, fresh = "lipiparse-acme-20200101T000000Z.tar.gz.enc", "lipiparse-acme-29990101T000000Z.tar.gz.enc"
    for n in (old, old + ".sha256", fresh, fresh + ".sha256"):
        (folder / n).write_bytes(b"x")
    long_ago = 946684800  # 2000-01-01
    for n in (old, old + ".sha256"):
        os.utime(folder / n, (long_ago, long_ago))
    r = run("backup_client.sh", "--keep", "7", CLIENT, vm=vm)
    assert r.returncode == 0, r.stdout + r.stderr
    left = {p.name for p in folder.iterdir()}
    assert old not in left and old + ".sha256" not in left and fresh in left
    assert len([n for n in left if n.endswith(".tar.gz.enc")]) == 2  # the new one and the kept one
    assert not [n for n in left if n.startswith(".work") or n.endswith(".partial")]  # no plaintext leftovers
    assert "sha256:" in r.stdout


@needs_sh
def test_a_wrong_core_env_key_means_no_backup_is_kept(vm):
    (vm.etc / CLIENT / "core.env").write_text(f"FILE_KEY={OTHER_KEY}\n", "utf-8")
    r = run("backup_client.sh", CLIENT, vm=vm)
    assert r.returncode != 0
    assert not list((vm.backups / CLIENT).glob("*.enc*"))
    assert not [p for p in (vm.backups / CLIENT).iterdir()]  # the work folder is removed too
