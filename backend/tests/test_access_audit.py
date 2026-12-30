"""Pre-launch audit (roadmap P0 items 11 and 12): tenant isolation, unauthorized file access, retention and deletion.
Only what test_tenancy, test_demo_scope, test_parties, test_templates, test_history_search, test_retention, test_locked_pdf and
test_drive do not already pin down: every route against another tenant, every route without a token, hostile ids,
Drive state per tenant, and that a deleted job leaves nothing behind, including in the database pages once decrypted."""
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from fastapi.testclient import TestClient

from core.app import create_app
from core.config import Config
from core.results import JobResult
from core.retention import run_retention
from core.search import reindex
from core.store import db_keys
from tests.jobstate import finish
from tests.keys import FILE_KEY
from tests.test_drive import connect as drive_connect, done_job as drive_done_job, drive_config, run_drive, system

TOKENS = {"token-a": ("tenant-a", "a@local"), "token-a2": ("tenant-a", "a2@local"), "token-b": ("tenant-b", "b@local")}
A, A2, B = ({"Authorization": f"Bearer {t}"} for t in ("token-a", "token-a2", "token-b"))
COLUMNS = [{"field": "narration", "header": "Narration"}, {"field": "amount", "header": "Amount"}]
MARK = "NARRATION-MARKER-7f3a91"
NOW = datetime(2026, 12, 19, 2, 0, tzinfo=timezone.utc)
ORIGINAL = b"%PDF-1.4 original bytes of tenant A"


def config(tmp_path, **kw) -> Config:
    return Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "none.yaml"), tokens=TOKENS,
                  dev_login=True, **kw)


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(config(tmp_path))) as c:
        yield c


def finished(store, tenant="tenant-a", user="a@local", name="statement.pdf", cells=(MARK,), images=None, locked=False) -> str:
    """A done job with a result, search rows and optional picture, as the worker leaves it."""
    job = store.create_job(tenant, user, name, ORIGINAL, decrypted=b"%PDF-1.4 decrypted copy " + MARK.encode() if locked else None)
    store.save_result(tenant, job.id, JobResult(COLUMNS, [{"narration": c, "amount": "1.00"} for c in cells], [], images=images))
    reindex(store, tenant, job.id)
    finish(store, job.id, "done")
    return job.id


def table_count(store, table, job_id) -> int:
    with store._db() as db:
        return db.execute(f"SELECT count(*) FROM {table} WHERE job_id = ?", (job_id,)).fetchone()[0]


# ---- another tenant cannot read, export, patch, compare or delete a job -------------------------------------------

def test_another_tenant_reaches_nothing_of_a_job_on_any_route(client):
    store = client.app.state.store
    mine, own_b = finished(store), finished(store, "tenant-b", "b@local", name="b.pdf")
    unknown = "0" * 32
    routes = [("GET", "", None), ("GET", "/file", None), ("GET", "/result", None), ("GET", "/result?revision=1", None),
              ("PATCH", "/result", {"base_revision": 1, "rows": []}), ("GET", "/export?format=csv", None),
              ("GET", "/export?format=xlsx", None), ("GET", "/export?format=md", None), ("DELETE", "", None)]
    for method, tail, body in routes:
        theirs = client.request(method, f"/jobs/{mine}{tail}", headers=B, json=body)
        nothing = client.request(method, f"/jobs/{unknown}{tail}", headers=B, json=body)
        assert theirs.status_code == 404 and theirs.json()["code"] == "not_found", (method, tail, theirs.text)
        assert (theirs.status_code, theirs.json()) == (nothing.status_code, nothing.json()), (method, tail)  # no existence oracle
    for pair in ({"job_id_1": mine, "job_id_2": own_b}, {"job_id_1": own_b, "job_id_2": mine}):  # one side is theirs
        r = client.post("/compare", headers=B, json=pair)
        assert r.status_code == 404 and r.json()["code"] == "not_found", r.text
    assert client.post(f"/jobs/{mine}/drive/retry", headers=B).status_code == 404  # drive off here: still not found, never 200

    # nothing happened to the owner's job
    assert client.get(f"/jobs/{mine}/file", headers=A).content == ORIGINAL
    result = client.get(f"/jobs/{mine}/result", headers=A).json()
    assert result["revision"] == 1 and result["rows"][0]["narration"] == MARK
    assert [j["id"] for j in client.get("/jobs", headers=A).json()] == [mine]
    assert [j["id"] for j in client.get("/jobs", headers=B).json()] == [own_b]


def test_another_tenants_job_id_is_not_a_party_template_or_search_path(client):
    """The job id is never accepted where another tenant's id would be read: not as a party or template, not in a search."""
    store = client.app.state.store
    mine = finished(store)
    up = client.post("/jobs", headers=B, data={"party_id": mine, "template_id": mine},
                     files={"file": ("s.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert up.status_code == 404
    assert client.get("/search", headers=B, params={"q": MARK}).json() == []
    assert client.get(f"/jobs/{mine}/file", headers=A2).status_code == 200  # a colleague in the same firm tenant shares it, by design


# ---- every route needs a token ---------------------------------------------------------------------------------------

def test_every_route_but_the_two_public_ones_refuses_a_missing_or_bad_token(tmp_path):
    app = create_app(drive_config(tmp_path))  # Drive on, so its routes are reachable too
    public = {"/public-config", "/status"}
    checked = []
    with TestClient(app) as c:
        paths = {p: ms for p, ms in app.openapi()["paths"].items() if p not in public}  # every route the app serves
        assert sum(len(ms) for ms in paths.values()) >= 20  # the whole API, not a handful
        for path, methods in paths.items():
            url = re.sub(r"\{[a-z_]+\}", "x", path)
            for method in (m.upper() for m in methods):
                for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic YTpi"}, {"Authorization": "Bearer"}):
                    r = c.request(method, url, headers=headers, json={} if method in ("POST", "PUT", "PATCH") else None)
                    assert r.status_code == 401 and r.json()["code"] == "unauthorized", (method, path, headers, r.status_code, r.text)
                checked.append((method, path))
        assert ("POST", "/jobs") in checked and ("GET", "/jobs/{job_id}/file") in checked and ("DELETE", "/me/drive") in checked


def test_an_oversized_or_odd_authorization_header_is_a_401_not_a_500(client):
    for value in ("Bearer " + "A" * 20_000, "bearer\tx", "Bearer a b c", "Negotiate x", "\x7f"):
        try:
            r = client.get("/jobs", headers={"Authorization": value})
        except Exception:  # the client itself refused to send a header that is not valid HTTP
            continue
        assert r.status_code == 401, (value[:20], r.status_code)


# ---- storage keys cannot be steered by an id ------------------------------------------------------------------------

HOSTILE = ["..", "%2e%2e", "..%2F..%2Ftenant-b%2Fx", "a%2Fb", "%5C..%5Cx", "CON", "a.b", "x" * 3000, "%00", "tenant-b%2F" + "0" * 32]


@pytest.mark.parametrize("job_id", HOSTILE)
def test_hostile_job_ids_are_not_found_and_touch_no_file(client, job_id):
    store = client.app.state.store
    finished(store, "tenant-b", "b@local")
    before = sorted(str(p) for p in store.storage.root.rglob("*"))
    for method, tail in (("GET", ""), ("GET", "/file"), ("GET", "/result"), ("GET", "/export?format=csv"), ("DELETE", ""),
                         ("PATCH", "/result"), ("POST", "/drive/retry")):
        r = client.request(method, f"/jobs/{job_id}{tail}", headers=A, json={"base_revision": 1, "rows": []} if method == "PATCH" else None)
        assert r.status_code in (404, 405), (method, tail, r.status_code, r.text)
        assert r.status_code != 500
    assert before == sorted(str(p) for p in store.storage.root.rglob("*"))  # nothing was created or deleted


@pytest.mark.parametrize("value", ["../x", "..\\x", "a/../../b", "%2e%2e", "\x00", "x" * 5000])
def test_hostile_party_and_template_ids_are_404_and_store_nothing(client, value):
    r = client.post("/jobs", headers=A, data={"party_id": value}, files={"file": ("s.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert r.status_code == 404, r.text
    r = client.post("/jobs", headers=A, data={"template_id": value}, files={"file": ("s.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert r.status_code == 404, r.text
    assert client.get("/jobs", headers=A).json() == []
    assert client.get(f"/templates/{quote(value, safe='')}", headers=A).status_code in (404, 422)


# ---- Drive state is per tenant ------------------------------------------------------------------------------------

def test_drive_connection_and_status_do_not_cross_tenants(tmp_path):
    with system(tmp_path) as (client, store, fake):  # Drive on, a fake Google, the real export module
        drive_connect(client, A)
        job = drive_done_job(store)
        store.queue_drive_upload("tenant-a", job.id)  # what the worker does when a job reaches done
        run_drive(client)
        assert client.get(f"/jobs/{job.id}", headers=A).json()["drive_status"] == "done" and fake.uploads
        # B (another tenant) sees no connection, no job, and cannot queue or retry A's save
        assert client.get("/me/settings", headers=B).json()["drive_connected"] is False
        assert client.get(f"/jobs/{job.id}", headers=B).status_code == 404
        assert client.post(f"/jobs/{job.id}/drive/retry", headers=B).status_code == 404
        # B disconnecting, even asking for its server copies to go, removes none of A's
        b_job = drive_done_job(store, "tenant-b", "b@local", name="b.pdf")
        r = client.request("DELETE", "/me/drive", headers=B, json={"delete_server_copies": True})
        assert r.status_code == 200 and r.json()["deleted_jobs"] == 1
        assert store.get_job("tenant-b", b_job.id) is None and store.get_job("tenant-a", job.id) is not None
        assert client.get("/me/settings", headers=A).json()["drive_connected"] is True
        # a colleague of A in the same tenant has no connection of their own either: a token is per user
        assert client.get("/me/settings", headers=A2).json()["drive_connected"] is False


# ---- deletion leaves nothing behind ---------------------------------------------------------------------------------

def test_deleting_a_job_leaves_no_file_result_picture_or_search_row(client):
    store = client.app.state.store
    picture = [{"page": 1, "format": "png", "data": b"\x89PNG" + MARK.encode()}]
    gone_id = finished(store, cells=("one " + MARK, "two"), images=picture, locked=True)
    other = finished(store, cells=("kept",), images=[{"page": 1, "format": "png", "data": b"\x89PNGkept"}])
    store.save_result("tenant-a", gone_id, JobResult(COLUMNS, [{"narration": "edited " + MARK, "amount": "2"}], [], revision=2,
                                                      edited_by_user=True))
    assert store.storage.list("tenant-a") and table_count(store, "results", gone_id) == 2 and table_count(store, "images", gone_id) == 1
    assert client.delete(f"/jobs/{gone_id}", headers=A).status_code == 204
    assert store.get_job("tenant-a", gone_id) is None
    assert store.read_file("tenant-a", gone_id) is None and store.read_input("tenant-a", gone_id) is None
    assert [k for k in store.storage.list("tenant-a") if gone_id in k] == []  # the original and the decrypted copy
    assert [table_count(store, t, gone_id) for t in ("results", "images", "search_index")] == [0, 0, 0]
    assert client.get(f"/jobs/{gone_id}/result", headers=A).status_code == 404
    assert client.get(f"/jobs/{gone_id}/file", headers=A).status_code == 404
    assert client.get("/search", headers=A, params={"q": "MARKER"}).json() == []
    with store._db() as db:
        audit = [tuple(r) for r in db.execute("SELECT client_id, job_id, event, reason FROM audit")]
    assert audit == [("tenant-a", gone_id, "user_delete", None)]  # an id and an event, never content
    assert MARK not in repr(audit)
    # the neighbour is whole
    assert table_count(store, "results", other) == 1 and table_count(store, "images", other) == 1 and table_count(store, "search_index", other) > 0
    assert client.get(f"/jobs/{other}/file", headers=A).content == ORIGINAL


def test_retention_removes_every_trace_of_an_expired_job_and_keeps_the_rest(tmp_path):
    with TestClient(create_app(config(tmp_path))) as client:
        store = client.app.state.store
        picture = [{"page": 1, "format": "png", "data": b"\x89PNG" + MARK.encode()}]
        old = finished(store, images=picture, locked=True)
        young = finished(store, "tenant-b", "b@local", images=picture)
        with store._db() as db:
            db.execute("UPDATE jobs SET created_at = ? WHERE id = ?", ((NOW - timedelta(days=31)).isoformat(), old))
            db.execute("UPDATE jobs SET created_at = ? WHERE id = ?", ((NOW - timedelta(days=29)).isoformat(), young))
        report = run_retention(NOW, store=store, config=config(tmp_path))
        assert [(d.client_id, d.job_id, d.reason) for d in report.deleted] == [("tenant-a", old, "retention_expired")]
        assert run_retention(NOW, store=store, config=config(tmp_path)).deleted == []  # a second run deletes nothing
        assert store.get_job("tenant-a", old) is None
        assert [k for k in store.storage.list("tenant-a") if old in k] == []
        assert [table_count(store, t, old) for t in ("results", "images", "search_index")] == [0, 0, 0]
        assert store.get_job("tenant-b", young) is not None and table_count(store, "images", young) == 1
        assert client.get(f"/jobs/{young}/file", headers=B).content == ORIGINAL


# ---- the narration is gone from the database pages, not only from the rows -------------------------------------------

def decrypted_pages(path, key_hex: str, page_size: int = 4096):
    """Every page of a SQLCipher 4 file (main database or WAL), decrypted: freed pages and old WAL frames included, which the
    rows cannot show. Raw hex key, so the page key is the key itself; the last 80 bytes of a page are its IV and HMAC."""
    key, raw = bytes.fromhex(key_hex), path.read_bytes()
    pages = []
    if path.suffix == ".db" or path.name == "core.db":
        blocks = [(raw[i:i + page_size], 16 if i == 0 else 0) for i in range(0, len(raw) - page_size + 1, page_size)]
    else:  # WAL: a 32-byte header, then frames of a 24-byte header and a page
        blocks = [(raw[i + 24:i + 24 + page_size], 0) for i in range(32, len(raw) - page_size - 23, page_size + 24)]
    for block, skip in blocks:
        body, iv = block[skip:-80], block[-80:-64]
        pages.append(Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor().update(body))
    return pages


def marker_pages(tmp_path) -> dict:
    key = db_keys(FILE_KEY)[0]
    found = {}
    for name in ("core.db", "core.db-wal"):
        p = tmp_path / "data" / name
        found[name] = sum(MARK.encode() in page for page in decrypted_pages(p, key)) if p.exists() else 0
    return found


def test_a_deleted_job_leaves_no_narration_in_the_decrypted_database_or_wal(tmp_path):
    with TestClient(create_app(config(tmp_path))) as client:
        store = client.app.state.store
        with store._db() as held:  # another process (the worker) keeps the database open: the WAL stays, as on the VM
            held.execute("SELECT count(*) FROM sqlite_master").fetchone()
            job = finished(store, name=f"{MARK}.pdf", cells=[f"{MARK} row {i}" for i in range(40)],
                           images=[{"page": 1, "format": "png", "data": b"\x89PNG" + MARK.encode() * 50}])
            before = marker_pages(tmp_path)
            assert sum(before.values()) > 0, "the scanner must see the narration while the job exists"
            assert client.delete(f"/jobs/{job}", headers=A).status_code == 204
            after = marker_pages(tmp_path)
        assert after == {"core.db": 0, "core.db-wal": 0}, f"narration still readable with the key: {after}"
