"""Task B8: storage adapter, history setting with the 7-day grace, settings routes, full-text search."""
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config
from core.results import JobResult
from core.retention import run_retention
from core.search import fts_query, reindex
from core.storage import LocalStorage
from core.store import Store

NOW = datetime(2026, 12, 19, 2, 0, tzinfo=timezone.utc)
ORIGIN = "http://localhost:3000"
TOKENS = {"token-a": ("tenant-a", "a@local"), "token-a2": ("tenant-a", "a2@local"), "token-b": ("tenant-b", "b@local")}
A, A2, B = ({"Authorization": f"Bearer {t}"} for t in ("token-a", "token-a2", "token-b"))
GUJ = "ભાડું ચૂકવ્યું"
HIN = "किराया भुगतान"


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)


@pytest.fixture
def app(tmp_path):
    config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "none.yaml"),
                    tokens=TOKENS, dev_login=True)
    return create_app(config)


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


def done_job(store, tenant, user, cells, name="SECRET-NAME.pdf", age=timedelta(0), status="done"):
    """A finished job with one result row per cell, indexed for search like the worker does."""
    job = store.create_job(tenant, user, name, b"SECRET-BYTES")
    store.save_result(tenant, job.id, JobResult([{"field": "narration", "header": "Narration"}],
                                                [{"narration": c} for c in cells], []))
    reindex(store, tenant, job.id)
    with sqlite3.connect(store.db_path) as db:
        db.execute("UPDATE jobs SET created_at = ?, status = ? WHERE id = ?", ((NOW - age).isoformat(), status, job.id))
    return job


def search_rows(store, job_id):
    with sqlite3.connect(store.db_path) as db:
        return db.execute("SELECT count(*) FROM search_index WHERE job_id = ?", (job_id,)).fetchone()[0]


def gone(store, tenant, job) -> bool:
    return (store.get_job(tenant, job.id) is None and store.read_file(tenant, job.id) is None
            and not store._file(tenant, job.id).exists() and store.get_result(tenant, job.id) is None
            and search_rows(store, job.id) == 0)


def kept(store, tenant, job) -> bool:
    return (store.get_job(tenant, job.id) is not None and store.read_file(tenant, job.id) == b"SECRET-BYTES"
            and store.get_result(tenant, job.id) is not None and search_rows(store, job.id) > 0)


def audit_rows(store):
    with sqlite3.connect(store.db_path) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY seq")]


def history_off(store, tenant, user, at):
    from core.history import set_keep_history
    return set_keep_history(store, tenant, user, False, at)


# ---- storage -----------------------------------------------------------------------------------------------------

def test_stored_file_roundtrip_is_byte_identical(tmp_path, store):
    data = bytes(range(256)) * 300 + "ભાડું".encode()
    s = LocalStorage(tmp_path / "blobs", FILE_KEY)
    s.put("tenant-a/job1", data)
    assert s.get("tenant-a/job1") == data
    on_disk = (tmp_path / "blobs" / "tenant-a" / "job1.enc").read_bytes()
    assert on_disk != data and data not in on_disk and on_disk[:4] == b"LPE1"  # encrypted at rest
    assert s.list("tenant-a") == ["tenant-a/job1"] and s.list("tenant-b") == []
    s.delete("tenant-a/job1")
    s.delete("tenant-a/job1")  # missing is fine
    with pytest.raises(FileNotFoundError):
        s.get("tenant-a/job1")
    job = store.create_job("tenant-a", "a@local", "x.pdf", data)
    assert store.read_file("tenant-a", job.id) == data
    assert store._file("tenant-a", job.id).name.endswith(".enc")


@pytest.mark.parametrize("key", ["", "../x", "a/../../x", "a/..", "/etc/passwd", "C:/x", "C:x", "a\\b", "..\\x",
                                 "a//b", "a/", "/a", "a/b\x00c", ".", "a/.", ".hidden/x", "a./b", "a/CON",
                                 "a/nul.txt", "a b/c", "a/" + "x" * 200, None, 5])
def test_storage_rejects_unsafe_keys(tmp_path, key):
    s = LocalStorage(tmp_path / "blobs", FILE_KEY)
    for call in (lambda: s.put(key, b"x"), lambda: s.get(key), lambda: s.delete(key)):
        with pytest.raises(ValueError):
            call()
    assert not any((tmp_path).rglob("x")) and not (tmp_path / "passwd").exists()


def test_storage_list_rejects_traversal_prefix(tmp_path):
    s = LocalStorage(tmp_path / "blobs", FILE_KEY)
    (tmp_path / "secret.gz").write_bytes(b"x")
    for prefix in ("..", "../", "a/../..", "/"):
        with pytest.raises(ValueError):
            s.list(prefix)


def test_store_keeps_rejecting_unsafe_ids(store):
    with pytest.raises(ValueError):
        store.create_job("../evil", "u", "x.pdf", b"x")


def test_file_download_is_original_bytes(client):
    data = b"%PDF-1.4\n" + bytes(range(256)) * 50
    job = client.post("/jobs", headers=A, files={"file": ("st.pdf", data, "application/pdf")}).json()
    r = client.get(f"/jobs/{job['id']}/file", headers=A)
    assert r.status_code == 200 and r.content == data
    assert client.get(f"/jobs/{job['id']}/file", headers=B).status_code == 404


def test_existing_database_and_files_are_migrated(tmp_path):
    """A B7 database (no settings or search tables) and a raw (pre-encryption) file keep working; the file is not served
    (Task 2 converts it) but retention still deletes it."""
    db_path, files = tmp_path / "core.db", tmp_path / "files"
    with sqlite3.connect(db_path) as db:
        db.executescript("""
            CREATE TABLE jobs (seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, client_id TEXT NOT NULL,
              user_id TEXT NOT NULL, name TEXT NOT NULL, party_id TEXT, content_type TEXT, status TEXT NOT NULL DEFAULT
              'queued', error_code TEXT, error_message TEXT, created_at TEXT NOT NULL, max_pages INTEGER);
            CREATE TABLE results (job_id TEXT NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL,
              created_at TEXT NOT NULL, PRIMARY KEY (job_id, revision));
            CREATE TABLE audit (seq INTEGER PRIMARY KEY AUTOINCREMENT, client_id TEXT NOT NULL, job_id TEXT,
              event TEXT NOT NULL, reason TEXT, at TEXT NOT NULL);
            INSERT INTO jobs (id, client_id, user_id, name, status, created_at)
              VALUES ('oldjob', 'firm', 'u@x', 'old.pdf', 'done', '2026-12-18T00:00:00+00:00');
            INSERT INTO results VALUES ('oldjob', 1, '{"columns": [], "rows": [{"n": "rent paid"}], "checks": []}', 'x');
        """)
    (files / "firm").mkdir(parents=True)
    (files / "firm" / "oldjob").write_bytes(b"RAW-OLD")
    store = Store(str(db_path), str(files), file_key=FILE_KEY)
    from core.history import settings_of
    assert settings_of(store, "firm", "u@x") == {"keep_history": True}
    reindex(store, "firm", "oldjob")
    assert [h["job_id"] for h in store.search("firm", "u@x", fts_query("rent"), 10, 0)] == ["oldjob"]
    assert store.delete_job("firm", "oldjob") and not (files / "firm" / "oldjob").exists()
    Store(str(db_path), str(files), file_key=FILE_KEY)  # opening twice is fine


def test_search_index_uses_fts5_secure_delete(store):
    """Deleted documents' words are removed from the FTS5 index at once, not left in old segments until a merge."""
    with store._db() as db:
        assert db.execute("SELECT v FROM search_index_config WHERE k = 'secure-delete'").fetchone()[0] == 1


# ---- retention and history ---------------------------------------------------------------------------------------

def test_job_older_than_30_days_removed(store):
    old = done_job(store, "firm", "u@x", ["rent"], age=timedelta(days=31))
    recent = done_job(store, "firm", "u@x", ["rent"], age=timedelta(days=29))
    report = run_retention(NOW, store=store, config=Config())
    assert gone(store, "firm", old) and kept(store, "firm", recent)
    assert [(d.job_id, d.reason) for d in report.deleted] == [(old.id, "retention_expired")]


def test_history_off_keeps_7_days_then_deletes_files_results_and_fts_rows(store):
    job = done_job(store, "firm", "u@x", ["rent"], age=timedelta(days=20))
    other_user = done_job(store, "firm", "v@x", ["rent"], age=timedelta(days=5))
    history_off(store, "firm", "u@x", NOW)
    new_job = done_job(store, "firm", "u@x", ["rent"], age=timedelta(days=-3))  # created 3 days after switching off
    queued = done_job(store, "firm", "u@x", ["rent"], age=timedelta(days=-1), status="queued")
    assert run_retention(NOW + timedelta(days=6, hours=23), store=store, config=Config()).deleted == []
    assert kept(store, "firm", job)
    report = run_retention(NOW + timedelta(days=7, minutes=1), store=store, config=Config())
    assert [(d.job_id, d.reason) for d in report.deleted] == [(job.id, "history_off")]
    assert gone(store, "firm", job)
    assert kept(store, "firm", other_user)  # another user's history is not theirs to delete
    assert kept(store, "firm", new_job)  # 7 days from its own creation
    report = run_retention(NOW + timedelta(days=10, minutes=1), store=store, config=Config())
    assert [d.job_id for d in report.deleted] == [new_job.id]
    assert store.get_job("firm", queued.id)  # not finished: left to the worker, deleted once done


def test_history_back_on_within_7_days_cancels_deletion(store):
    from core.history import set_keep_history, settings_of
    job = done_job(store, "firm", "u@x", ["rent"], age=timedelta(days=2))
    assert history_off(store, "firm", "u@x", NOW) == {"keep_history": False,
                                                       "delete_after": (NOW + timedelta(days=7)).isoformat()}
    # switching off again does not extend the grace
    history_off(store, "firm", "u@x", NOW + timedelta(days=3))
    assert settings_of(store, "firm", "u@x")["delete_after"] == (NOW + timedelta(days=7)).isoformat()
    assert set_keep_history(store, "firm", "u@x", True, NOW + timedelta(days=6)) == {"keep_history": True}
    assert run_retention(NOW + timedelta(days=8), store=store, config=Config()).deleted == []
    assert kept(store, "firm", job)
    assert audit_rows(store) == []


def test_deletion_writes_audit_row_without_content(store, client):
    job = done_job(store, "firm", "u@x", ["SECRET-CELL"], age=timedelta(days=9))
    history_off(store, "firm", "u@x", NOW - timedelta(days=8))
    run_retention(NOW, store=store, config=Config())
    rows = audit_rows(store)
    assert [{k: r[k] for k in ("client_id", "job_id", "event", "reason", "at")} for r in rows] == [
        {"client_id": "firm", "job_id": job.id, "event": "retention_delete", "reason": "history_off", "at": NOW.isoformat()}]
    assert "SECRET" not in repr(rows)
    # a user's own delete is audited too
    up = client.post("/jobs", headers=A, files={"file": ("SECRET.pdf", b"%PDF-1.4 SECRET-BYTES", "application/pdf")}).json()
    assert client.delete(f"/jobs/{up['id']}", headers=A).status_code == 204
    rows = audit_rows(client.app.state.store)
    assert [(r["client_id"], r["job_id"], r["event"]) for r in rows] == [("tenant-a", up["id"], "user_delete")]
    assert "SECRET" not in repr(rows)


def test_other_tenant_untouched_by_retention(store):
    a = done_job(store, "firm-a", "u@x", ["rent"], age=timedelta(days=10))
    b_same_user = done_job(store, "firm-b", "u@x", ["rent"], age=timedelta(days=10))  # same user id, other tenant
    b_old = done_job(store, "firm-b", "w@x", ["rent"], age=timedelta(days=29))
    history_off(store, "firm-a", "u@x", NOW - timedelta(days=8))
    run_retention(NOW, store=store, config=Config())
    assert gone(store, "firm-a", a)
    assert kept(store, "firm-b", b_same_user) and kept(store, "firm-b", b_old)


def test_retention_continues_after_a_failed_delete(store, monkeypatch):
    bad = done_job(store, "firm", "u@x", ["rent"], age=timedelta(days=40))
    good = done_job(store, "firm", "u@x", ["rent"], age=timedelta(days=40))
    real = store.storage.delete

    def flaky(key):
        if key.endswith(bad.id):
            raise OSError("disk")
        real(key)
    monkeypatch.setattr(store.storage, "delete", flaky)
    report = run_retention(NOW, store=store, config=Config())
    assert [d.job_id for d in report.deleted] == [good.id] and gone(store, "firm", good)
    assert kept(store, "firm", bad)  # nothing half-deleted: retried next run
    assert [r["job_id"] for r in audit_rows(store)] == [good.id]


# ---- settings routes ---------------------------------------------------------------------------------------------

def test_settings_default_toggle_and_delete_after(client, app):
    app.state.clock = lambda: NOW
    assert client.get("/me/settings", headers=A).json() == {"keep_history": True}
    r = client.put("/me/settings", headers=A, json={"keep_history": False})
    assert r.status_code == 200 and r.json() == {"keep_history": False, "delete_after": (NOW + timedelta(days=7)).isoformat()}
    assert client.get("/me/settings", headers=A).json()["keep_history"] is False
    assert client.get("/me/settings", headers=A2).json() == {"keep_history": True}  # per user
    assert client.get("/me/settings", headers=B).json() == {"keep_history": True}  # per tenant
    assert client.put("/me/settings", headers=A, json={"keep_history": True}).json() == {"keep_history": True}
    assert client.get("/me/settings").status_code == 401


@pytest.mark.parametrize("body", [b'{"keep_history": "false"}', b'{"keep_history": 0}', b'{"keep_history": null}',
                                  b'{}', b'[]', b'true', b'not json', b'', b'{"keep_history": true, "x": 1}'])
def test_settings_validation(client, body):
    r = client.put("/me/settings", headers={**A, "Content-Type": "application/json"}, content=body)
    assert r.status_code == 422 and r.json()["code"] == "invalid_request"
    assert client.get("/me/settings", headers=A).json() == {"keep_history": True}


# ---- search ------------------------------------------------------------------------------------------------------

def test_search_is_scoped_by_client_and_user(client):
    store = client.app.state.store
    mine = done_job(store, "tenant-a", "a@local", ["Rent paid to landlord"], name="mine.pdf")
    done_job(store, "tenant-a", "a2@local", ["Rent paid colleague"])
    done_job(store, "tenant-b", "a@local", ["Rent paid other tenant same user id"])
    hits = client.get("/search", headers=A, params={"q": "rent"}).json()
    assert hits == [{"job_id": mine.id, "job_name": "mine.pdf", "row": 0, "text": "Rent paid to landlord"}]
    assert [h["text"] for h in client.get("/search", headers=A2, params={"q": "rent"}).json()] == ["Rent paid colleague"]
    assert client.get("/search", params={"q": "rent"}).status_code == 401


def test_search_matches_job_name_prefix_and_gujarati_hindi(client):
    store = client.app.state.store
    job = done_job(store, "tenant-a", "a@local", [GUJ, HIN, "salary"], name="જાન્યુઆરી statement.pdf")
    get = lambda q: client.get("/search", headers=A, params={"q": q}).json()
    assert [(h["row"], h["text"]) for h in get("ભાડું")] == [(0, GUJ)]
    assert [(h["row"], h["text"]) for h in get("चूकव्यु")] == []  # no false hit across scripts
    assert [(h["row"], h["text"]) for h in get("भुगतान")] == [(1, HIN)]
    assert [(h["row"], h["text"]) for h in get("ભાડ")] == [(0, GUJ)]  # typed so far: prefix
    assert [h["row"] for h in get("sal")] == [2]
    assert get("જાન્યુઆરી") == [{"job_id": job.id, "job_name": job.name, "row": None, "text": job.name}]


@pytest.mark.parametrize("q", ['"', 'AND OR (', '*', 'NEAR(a b)', 'a"b', "rent' OR 1=1 --", ')))', 'col:rent',
                               '^rent', '-', '{a b}', '"rent', 'rent AND', 'NOT', '  ', '\x00'])
def test_fts_syntax_in_query_never_500(client, q):
    store = client.app.state.store
    done_job(store, "tenant-a", "a@local", ["rent paid"])
    r = client.get("/search", headers=A, params={"q": q})
    assert r.status_code == 200 and isinstance(r.json(), list)


def test_fts_query_quotes_every_term():
    assert fts_query('rent "paid') == '"rent"* "paid"*'
    assert fts_query("* AND ( ") == '"AND"*'
    assert fts_query("*") is None and fts_query("") is None


def test_search_limits(client):
    store = client.app.state.store
    done_job(store, "tenant-a", "a@local", [f"rent {i}" for i in range(60)])
    get = lambda **p: client.get("/search", headers=A, params={"q": "rent", **p})
    assert len(get().json()) == 50
    assert len(get(offset=50).json()) == 10
    assert get(offset=10_000).json()["code"] == "invalid_request"
    assert get(q="x" * 201).json()["code"] == "invalid_request"


def test_search_rows_deleted_with_file(client):
    store = client.app.state.store
    job = done_job(store, "tenant-a", "a@local", ["rent paid"])
    assert client.delete(f"/jobs/{job.id}", headers=B).status_code == 404  # another tenant cannot delete
    assert search_rows(store, job.id) > 0
    assert client.delete(f"/jobs/{job.id}", headers=A).status_code == 204
    assert gone(store, "tenant-a", job)
    assert client.get("/search", headers=A, params={"q": "rent"}).json() == []


def test_reindex_replaces_rows(store):
    job = done_job(store, "firm", "u@x", ["rent"])
    store.save_result("firm", job.id, JobResult([{"field": "narration", "header": "N"}], [{"narration": "salary"}], [],
                                                revision=2))
    reindex(store, "firm", job.id)
    assert store.search("firm", "u@x", fts_query("rent"), 10, 0) == []
    assert [h["text"] for h in store.search("firm", "u@x", fts_query("salary"), 10, 0)] == ["salary"]


def test_worker_indexes_revision_1(tmp_path):
    from tests.test_pipeline import new_job, system, work
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)  # user u@local, name statement.pdf; the stubs return no rows
        assert search_rows(store, job.id) == 0
        work(store, registry)
        assert [h["job_id"] for h in store.search("tenant-a", "u@local", fts_query("statement"), 10, 0)] == [job.id]
