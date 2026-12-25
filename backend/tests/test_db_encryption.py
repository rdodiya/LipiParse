"""core.db and its WAL are encrypted (SQLCipher) under a key derived from FILE_KEY."""
import base64
import re
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from core.app import create_app
from core import rekey_db, store as store_module
from core.config import Config
from core.results import JobResult
from core.search import fts_query
from core.rekey_db import rekey
from core.store import DatabaseKeyError, Store, connect, db_keys, open_key
from tests.keys import FILE_KEY, OTHER_KEY

NEEDLES = ("SECRET-NAME.pdf", "SECRET-PARTY", "SECRET-CELL")


def test_database_and_wal_hold_no_readable_values(tmp_path):
    store = Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)
    with store._db() as held:  # held open (and used), so core.db-wal still exists while we scan
        held.execute("SELECT count(*) FROM sqlite_master").fetchone()
        party = store.add_party("t", "SECRET-PARTY")
        job = store.create_job("t", "u", "SECRET-NAME.pdf", b"x", party_id=party["id"])
        store.save_result("t", job.id, JobResult([{"field": "a", "header": "A"}], [{"a": "SECRET-CELL"}], []),
                          search_rows=[(0, "SECRET-CELL")])
        raw = b"".join(p.read_bytes() for p in tmp_path.glob("core.db*"))
        assert (tmp_path / "core.db-wal").exists()
    assert not any(n.encode() in raw for n in NEEDLES)
    plain = sqlite3.connect(tmp_path / "core.db")
    with pytest.raises(sqlite3.DatabaseError):
        plain.execute("SELECT count(*) FROM sqlite_master")
    plain.close()
    assert store.search("t", "u", fts_query("SECRET"), 10, 0)  # search still works


def test_temp_data_stays_in_memory(tmp_path):
    with Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)._db() as db:
        assert db.execute("PRAGMA temp_store").fetchone()[0] == 2


def test_database_key_is_derived_not_the_file_key():
    (key,) = db_keys(FILE_KEY)
    assert len(key) == 64 and key != base64.urlsafe_b64decode(FILE_KEY).hex()
    assert db_keys(f"{FILE_KEY},{OTHER_KEY}") == [key, db_keys(OTHER_KEY)[0]]


def test_core_never_imports_sqlite3():
    core = Path(__file__).resolve().parent.parent / "core"
    assert [p.name for p in core.glob("*.py") if re.search(r"^\s*(import|from)\s+sqlite3\b", p.read_text("utf-8"), re.M)] == []


def snapshot(d):
    return {p.name: p.read_bytes() for p in d.iterdir() if p.is_file()}


def test_wrong_key_stops_the_app_and_leaves_the_file(tmp_path):
    data = tmp_path / "data"
    Store(str(data / "core.db"), str(data / "files"), file_key=FILE_KEY)
    before = snapshot(data)
    with pytest.raises(ValueError, match="wrong or replaced key") as e:
        create_app(Config(file_key=OTHER_KEY, data_dir=str(data), modules_file=str(tmp_path / "none.yaml")))
    assert snapshot(data) == before
    assert not any(k in str(e.value) for k in (FILE_KEY, OTHER_KEY, *db_keys(f"{FILE_KEY},{OTHER_KEY}")))


def test_unencrypted_database_is_refused_unchanged(tmp_path):
    path = tmp_path / "core.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE jobs (id TEXT)")
        db.commit()
    before = path.read_bytes()
    with pytest.raises(DatabaseKeyError, match="not encrypted"):
        Store(str(path), str(tmp_path / "files"), file_key=FILE_KEY)
    assert path.read_bytes() == before and sorted(p.name for p in tmp_path.iterdir()) == ["core.db"]


def test_refusal_creates_no_folder(tmp_path):
    data = tmp_path / "data"
    Store(str(data / "core.db"), str(data / "files"), file_key=FILE_KEY)
    files = tmp_path / "elsewhere" / "files"
    with pytest.raises(DatabaseKeyError):
        Store(str(data / "core.db"), str(files), file_key=OTHER_KEY)
    assert not files.parent.exists()


def test_any_listed_key_opens(tmp_path):
    db, files = str(tmp_path / "core.db"), str(tmp_path / "files")
    job = Store(db, files, file_key=OTHER_KEY).create_job("t", "u", "a.pdf", b"x")  # files also need OTHER_KEY to stay readable
    assert Store(db, files, file_key=f"{FILE_KEY},{OTHER_KEY}").get_job("t", job.id)


def test_refusal_leaves_a_crashed_writers_wal_alone(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst with space #1 %"
    src.mkdir(), dst.mkdir()
    store = Store(str(src / "core.db"), str(src / "files"), file_key=FILE_KEY)
    with closing(connect(str(src / "core.db"), db_keys(FILE_KEY)[0])) as held:  # keeps core.db-wal from being checkpointed
        held.execute("PRAGMA wal_autocheckpoint = 0")
        held.execute("SELECT count(*) FROM jobs").fetchone()  # joins the WAL, so closing the writer's connection does not checkpoint
        job = store.create_job("t", "u", "a.pdf", b"x")
        for name in ("core.db", "core.db-wal", "core.db-shm"):  # what a killed writer leaves behind
            shutil.copy2(src / name, dst / name)
    assert (dst / "core.db-wal").stat().st_size > 0
    before = {n: b for n, b in snapshot(dst).items() if n != "core.db-shm"}  # -shm is a lock index SQLite rebuilds on any read
    with pytest.raises(DatabaseKeyError, match="wrong or replaced key"):
        Store(str(dst / "core.db"), str(dst / "files"), file_key=OTHER_KEY)
    assert {n: b for n, b in snapshot(dst).items() if n != "core.db-shm"} == before and not (dst / "files").exists()
    assert Store(str(dst / "core.db"), str(dst / "files"), file_key=FILE_KEY).get_job("t", job.id)


def test_a_locked_database_is_not_reported_as_a_wrong_key(tmp_path, monkeypatch):
    path = str(tmp_path / "core.db")
    with closing(connect(path, db_keys(FILE_KEY)[0])) as locker:  # rollback-journal mode: an exclusive lock blocks readers
        locker.execute("CREATE TABLE t (x)")
        locker.execute("BEGIN EXCLUSIVE")
        monkeypatch.setattr(store_module, "connect", lambda p, k, **kw: connect(p, k, timeout=0.2, **kw))
        with pytest.raises(Exception) as e:
            Store(path, str(tmp_path / "files"), file_key=FILE_KEY)
    assert not isinstance(e.value, DatabaseKeyError) and "wrong or replaced key" not in str(e.value)
    assert "locked" in str(e.value)


def test_rekey_moves_the_database_to_the_first_key(tmp_path):
    db, files = str(tmp_path / "core.db"), str(tmp_path / "files")
    job = Store(db, files, file_key=OTHER_KEY).create_job("t", "u", "a.pdf", b"x")
    assert rekey(db, f"{FILE_KEY},{OTHER_KEY}") is True
    assert rekey(db, f"{FILE_KEY},{OTHER_KEY}") is False  # already done
    assert Store(db, files, file_key=f"{FILE_KEY},{OTHER_KEY}").get_job("t", job.id)
    assert open_key(db, db_keys(FILE_KEY)) == db_keys(FILE_KEY)[0]
    with pytest.raises(DatabaseKeyError):
        open_key(db, db_keys(OTHER_KEY))


def test_rekey_without_a_database_creates_nothing(tmp_path):
    assert rekey(str(tmp_path / "core.db"), FILE_KEY) is False and list(tmp_path.iterdir()) == []


def test_rekey_cli_never_prints_a_key(tmp_path, monkeypatch, capsys):
    Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=OTHER_KEY)
    monkeypatch.setenv("DATA_DIR", str(tmp_path)); monkeypatch.setenv("FILE_KEY", f"{FILE_KEY},{OTHER_KEY}")
    monkeypatch.setenv("CORE_ENV", str(tmp_path / "none.env"))
    rekey_db.main()
    out = capsys.readouterr()
    assert "re-keyed" in out.out
    assert not any(k in out.out + out.err for k in (FILE_KEY, OTHER_KEY, *db_keys(f"{FILE_KEY},{OTHER_KEY}")))
