"""core.db and its WAL are encrypted (SQLCipher) under a key derived from FILE_KEY."""
import base64
import re
import sqlite3
from pathlib import Path

import pytest

from core.results import JobResult
from core.search import fts_query
from core.store import Store, db_keys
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
