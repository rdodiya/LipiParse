"""Locked PDFs and page limits through POST /jobs and the worker (Task B10).

Rules under test: the password is used in memory at upload only; the original (encrypted) upload stays as the download;
the worker reads a derived decrypted copy; nothing is stored or counted when the password is missing or wrong.
"""
import contextlib
import io
import logging
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pypdf import PdfReader

from contracts.stubs import create_stub, serve_in_thread
from tests.dbdump import db_text
from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config
from core.retention import run_retention
from core.worker import run_once
from modules.policy_demo.app import create_app as create_demo_policy
from modules.policy_demo.service import LIFETIME_SCANS, MAX_PAGES
from tests.pdfs import make_pdf, objstm_bomb_pdf, page_texts

ORIGIN = "http://localhost:3000"
TOKENS = {"token-a": ("tenant-a", "a@local"), "token-b": ("tenant-b", "b@local"), "demo-u": ("demo", "u@local")}
A = {"Authorization": "Bearer token-a"}
DEMO = {"Authorization": "Bearer demo-u"}
PASSWORD = "Tr0ub4dor&3-MARKER"


def spy_on_ocr(app) -> list[bytes]:
    """Record every body the OCR module is sent."""
    received: list[bytes] = []

    @app.middleware("http")
    async def spy(request, call_next):
        if request.url.path == "/extract":
            received.append(await request.body())
        return await call_next(request)

    return received


def answer_extract(app, body, status=200):
    """Answer POST /extract with a fixed JSON body, whatever is sent."""
    @app.middleware("http")
    async def fixed(request, call_next):
        if request.url.path == "/extract":
            return JSONResponse(body, status_code=status)
        return await call_next(request)


def pages_of(n: int) -> dict:
    return {"pages": [{"page": i, "width": 200, "height": 200, "blocks": [{"text": "Hello", "bbox": [20, 88, 60, 100]}]} for i in range(1, n + 1)]}


def limited_policy(max_pages: int = 3):
    """A policy that allows every scan with `limits.max_pages` and denies a file known to be longer (page_limit)."""
    app = create_stub("policy")
    asked: list[dict] = []

    @app.middleware("http")
    async def decide(request, call_next):
        if request.url.path == "/authorize":
            body = await request.json()
            asked.append(body)
            if (body.get("pages") or 0) > max_pages:
                return JSONResponse({"allow": False, "reason": "page_limit", "limits": {"max_pages": max_pages}})
            return JSONResponse({"allow": True, "reason": None, "limits": {"max_pages": max_pages}})
        return await call_next(request)

    app.asked = asked
    return app


@contextlib.contextmanager
def system(tmp_path, policy=None, ocr=None):
    """Stub ocr, document, export (and policy) modules and a core on one data dir; yields (client, store, registry, ocr_bodies)."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    ocr_app = ocr or create_stub("ocr")
    received = spy_on_ocr(ocr_app)
    with contextlib.ExitStack() as stack:
        urls = {"ocr": stack.enter_context(serve_in_thread(ocr_app)),
                "document.table": stack.enter_context(serve_in_thread(create_stub("document"))),
                "export": stack.enter_context(serve_in_thread(create_stub("export")))}
        if policy is not None:
            urls["policy"] = stack.enter_context(serve_in_thread(policy))
        (tmp_path / "modules.yaml").write_text(
            "modules:\n" + "".join(f"  {k}: {v}\n" for k, v in urls.items()) + "pipelines:\n  table: [ocr, document.table, export]\n", encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "modules.yaml"),
                        tokens=TOKENS, dev_login=True, demo_client_ids=frozenset({"demo"}))
        with TestClient(create_app(config)) as client:
            yield client, client.app.state.store, client.app.state.registry, received


def upload(client, data, name="statement.pdf", password=None, headers=A, **fields):
    form = {k: v for k, v in {"password": password, **fields}.items() if v is not None}
    return client.post("/jobs", headers=headers, files={"file": (name, data, "application/pdf")}, data=form)


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == code and body["retryable"] is False and body["message"]
    return body


def stored_files(tmp_path) -> list[Path]:
    return sorted((tmp_path / "data" / "files").rglob("*.enc"))


def work(store, registry):
    return run_once(store, registry, sleep=lambda _: None, backoff=0.01)


# ---- the password flow ---------------------------------------------------------------------------------------------

def test_locked_pdf_without_password_is_password_required(tmp_path):
    with system(tmp_path) as (client, store, registry, _):
        locked = make_pdf(password=PASSWORD)
        assert_error(upload(client, locked), 422, "password_required")
        assert_error(upload(client, locked, password=""), 422, "password_required")  # the frontend sends none; an empty field is the same
        assert client.get("/jobs", headers=A).json() == [] and stored_files(tmp_path) == []


def test_wrong_password_is_password_wrong(tmp_path):
    with system(tmp_path) as (client, store, registry, _):
        r = upload(client, make_pdf(password=PASSWORD), password="not-it")
        body = assert_error(r, 422, "password_wrong")
        assert "not-it" not in r.text and body["message"]
        assert client.get("/jobs", headers=A).json() == [] and stored_files(tmp_path) == []


@pytest.mark.parametrize("algorithm", ["RC4-128", "AES-128", "AES-256"])
def test_right_password_unlocks(tmp_path, algorithm):
    with system(tmp_path) as (client, store, registry, ocr_bodies):
        locked = make_pdf(2, PASSWORD, algorithm)
        r = upload(client, locked, password=PASSWORD)
        assert r.status_code == 200, r.text
        job = r.json()
        assert job["status"] == "queued" and "password" not in r.text and "locked" not in job
        assert work(store, registry) is True
        assert client.get(f"/jobs/{job['id']}", headers=A).json()["status"] == "done"
        assert len(ocr_bodies) == 1 and not PdfReader(io.BytesIO(ocr_bodies[0])).is_encrypted  # the OCR got the decrypted copy
        assert page_texts(ocr_bodies[0]) == ["Rent paid page 1", "Rent paid page 2"]
        # the original stays exactly as uploaded: encrypted, downloadable, byte-identical
        original = client.get(f"/jobs/{job['id']}/file", headers=A)
        assert original.status_code == 200 and original.content == locked
        assert PdfReader(io.BytesIO(original.content)).is_encrypted


def test_unlocked_job_is_flagged_and_has_a_derived_copy_under_its_own_key(tmp_path):
    with system(tmp_path) as (client, store, registry, _):
        job = upload(client, make_pdf(password=PASSWORD), password=PASSWORD).json()
        row = store.get_job("tenant-a", job["id"])
        assert row.locked is True
        key = f"tenant-a/{job['id']}"
        assert store.storage.get(key) != store.storage.get(f"{key}.unlocked")
        assert sorted(store.storage.list("tenant-a")) == [key, f"{key}.unlocked"]


def test_password_not_in_db_or_logs(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    with system(tmp_path) as (client, store, registry, _):
        locked = make_pdf(password=PASSWORD)
        responses = [upload(client, locked), upload(client, locked, password=PASSWORD + "x"), upload(client, locked, password=PASSWORD)]
        assert all(PASSWORD not in r.text for r in responses)
        job = responses[-1].json()
        assert work(store, registry) is True and client.get(f"/jobs/{job['id']}", headers=A).json()["status"] == "done"
        client.get(f"/jobs/{job['id']}/result", headers=A)
        client.delete(f"/jobs/{job['id']}", headers=A)
        upload(client, locked, password=PASSWORD)  # one more job so the database and the storage hold a live unlocked job
        rows = db_text(store)  # core.db bytes are ciphertext, so read the rows through the key
    needle = PASSWORD.encode()
    assert "tenant-a" in rows and PASSWORD not in rows  # the dump sees real rows, and the password is not among them
    assert PASSWORD not in caplog.text and PASSWORD + "x" not in caplog.text
    scanned = 0
    for path in (tmp_path / "data").rglob("*"):  # core.db files, every stored file (encrypted and decrypted)
        if path.is_file():
            raw = path.read_bytes()
            scanned += 1
            assert needle not in raw, path
            if path.suffix == ".enc":
                assert needle not in store.storage.get(path.relative_to(tmp_path / "data" / "files").as_posix().removesuffix(".enc")), path
    assert scanned >= 2


def test_non_pdf_upload_with_a_password_field_ignores_it(tmp_path):
    png = b"\x89PNG\r\n\x1a\n" + bytes(range(64))
    with system(tmp_path) as (client, store, registry, ocr_bodies):
        r = client.post("/jobs", headers=A, files={"file": ("scan.png", png, "image/png")}, data={"password": PASSWORD})
        assert r.status_code == 200, r.text
        assert store.get_job("tenant-a", r.json()["id"]).locked is False
        assert store.storage.list("tenant-a") == [f"tenant-a/{r.json()['id']}"]
        assert client.get(f"/jobs/{r.json()['id']}/file", headers=A).content == png


def test_unencrypted_pdf_with_a_password_field_ignores_it(tmp_path):
    plain = make_pdf(2)
    with system(tmp_path) as (client, store, registry, ocr_bodies):
        job = upload(client, plain, password="not-needed").json()
        assert store.get_job("tenant-a", job["id"]).locked is False
        assert work(store, registry) and ocr_bodies == [plain]


def test_pdf_that_opens_with_an_empty_password_needs_none_and_gets_no_derived_copy(tmp_path):
    open_locked = make_pdf(1, "")
    with system(tmp_path) as (client, store, registry, ocr_bodies):
        job = upload(client, open_locked).json()
        assert store.get_job("tenant-a", job["id"]).locked is False
        assert store.storage.list("tenant-a") == [f"tenant-a/{job['id']}"]
        assert work(store, registry) and ocr_bodies == [open_locked]


def test_corrupt_pdf_with_the_pdf_header_is_never_a_500(tmp_path):
    # ponytail: upload acts only on what it can read (a lock, a page count). An unreadable PDF is stored as uploaded and
    # the ocr module reports `corrupt_file` on the job (modules/ocr_liteparse tests); rejecting here would refuse PDFs
    # that PDFium can repair and pypdf cannot.
    with system(tmp_path) as (client, store, registry, _):
        r = upload(client, b"%PDF-1.7\n" + b"\x00" * 200, password=PASSWORD)
        assert r.status_code == 200 and r.json()["status"] == "queued"
        assert store.get_job("tenant-a", r.json()["id"]).locked is False


def test_failed_password_does_not_consume_a_demo_scan(tmp_path):
    with contextlib.ExitStack() as stack:
        policy = stack.enter_context(serve_in_thread(create_demo_policy(str(tmp_path / "policy.db"))))
        (tmp_path / "modules.yaml").write_text(f"modules:\n  policy: {policy}\n", encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "modules.yaml"), tokens=TOKENS, dev_login=True, rate_limit_jobs_per_min=0)
        with TestClient(create_app(config)) as client:
            locked, plain = make_pdf(password=PASSWORD), make_pdf()
            for attempt in (None, "wrong", "wrong2", None, "wrong3"):
                assert_error(upload(client, locked, password=attempt, headers=DEMO), 422, "password_required" if attempt is None else "password_wrong")
            assert upload(client, locked, password=PASSWORD, headers=DEMO).status_code == 200  # scan 1 of 2
            for scan in range(2, LIFETIME_SCANS + 1):  # the locked scan was scan 1
                assert upload(client, plain, headers=DEMO).status_code == 200, f"scan {scan} of {LIFETIME_SCANS}"
            assert upload(client, plain, headers=DEMO).status_code == 402


def test_an_invalid_party_does_not_consume_a_demo_scan(tmp_path):
    with contextlib.ExitStack() as stack:
        policy = stack.enter_context(serve_in_thread(create_demo_policy(str(tmp_path / "policy.db"))))
        (tmp_path / "modules.yaml").write_text(f"modules:\n  policy: {policy}\n", encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "modules.yaml"), tokens=TOKENS, dev_login=True, rate_limit_jobs_per_min=0)
        with TestClient(create_app(config)) as client:
            for _ in range(3):
                assert upload(client, make_pdf(), party_id="no-such-party", headers=DEMO).status_code == 404
            assert [upload(client, make_pdf(), headers=DEMO).status_code for _ in range(LIFETIME_SCANS + 1)] == [200] * LIFETIME_SCANS + [402]


# ---- the derived copy's life ---------------------------------------------------------------------------------------

def test_derived_copy_is_deleted_with_the_job(tmp_path):
    with system(tmp_path) as (client, store, registry, _):
        job = upload(client, make_pdf(password=PASSWORD), password=PASSWORD).json()
        assert len(stored_files(tmp_path)) == 2
        assert client.delete(f"/jobs/{job['id']}", headers=A).status_code == 204
        assert stored_files(tmp_path) == [] and store.storage.list("tenant-a") == []


def test_derived_copy_is_deleted_by_retention(tmp_path):
    with system(tmp_path) as (client, store, registry, _):
        job = upload(client, make_pdf(password=PASSWORD), password=PASSWORD).json()
        keep = upload(client, make_pdf(password=PASSWORD), password=PASSWORD).json()
        assert len(stored_files(tmp_path)) == 4
        config = client.app.state.config
        now = client.app.state.clock() + timedelta(days=config.retention_days + 1)
        report = run_retention(now, store=store, config=config)
        assert {d.job_id for d in report.deleted} == {job["id"], keep["id"]}
        assert stored_files(tmp_path) == [] and store.storage.list("tenant-a") == []


def test_worker_fails_a_locked_job_whose_derived_copy_is_missing(tmp_path):
    with system(tmp_path) as (client, store, registry, ocr_bodies):
        job = upload(client, make_pdf(password=PASSWORD), password=PASSWORD).json()
        store.storage.delete(f"tenant-a/{job['id']}.unlocked")
        work(store, registry)
        body = client.get(f"/jobs/{job['id']}", headers=A).json()
        assert body["status"] == "failed" and body["error"]["code"] == "file_missing" and ocr_bodies == []


def test_a_database_from_before_b10_is_migrated(tmp_path):
    from core.store import Store, connect, db_keys
    db_path = tmp_path / "old.db"
    with closing(connect(str(db_path), db_keys(FILE_KEY)[0])) as db:  # the B9 jobs table: no `locked` column, one existing job
        db.execute("CREATE TABLE jobs (seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, client_id TEXT NOT NULL, "
                   "user_id TEXT NOT NULL, name TEXT NOT NULL, party_id TEXT, content_type TEXT, status TEXT NOT NULL DEFAULT 'queued', "
                   "error_code TEXT, error_message TEXT, created_at TEXT NOT NULL, max_pages INTEGER)")
        db.execute("INSERT INTO jobs (id, client_id, user_id, name, created_at) VALUES ('old1', 'tenant-a', 'u', 'old.pdf', '2026-01-01')")
    store = Store(str(db_path), str(tmp_path / "files"), file_key=FILE_KEY)
    assert store.get_job("tenant-a", "old1").locked is False
    assert store.add_party("tenant-a", "Acme")["name"] == "Acme"


# ---- page limit ----------------------------------------------------------------------------------------------------

def test_page_limit_error_code(tmp_path):
    """Review Focus 3: a file over the page ceiling fails with `page_limit`, never a 500, in the worker and at upload."""
    # worker path, policy ceiling: the OCR reads 5 pages, the job's max_pages is 3
    ocr = create_stub("ocr")
    answer_extract(ocr, pages_of(5))
    with system(tmp_path / "w1", policy=limited_policy(3), ocr=ocr) as (client, store, registry, _):
        job = upload(client, make_pdf(1)).json()
        work(store, registry)
        body = client.get(f"/jobs/{job['id']}", headers=A).json()
        assert body["status"] == "failed" and body["error"]["code"] == "page_limit"
        assert "5 pages" in body["error"]["message"] and "3" in body["error"]["message"]
        assert client.get(f"/jobs/{job['id']}/result", headers=A).status_code == 409
    # worker path, the OCR module's own ceiling (non-retryable) is passed on with its code
    ocr = create_stub("ocr")
    answer_extract(ocr, {"code": "page_limit", "message": "the file has more than 50 pages", "retryable": False}, status=422)
    with system(tmp_path / "w2", ocr=ocr) as (client, store, registry, _):
        job = upload(client, make_pdf(1)).json()
        work(store, registry)
        body = client.get(f"/jobs/{job['id']}", headers=A).json()
        assert body["status"] == "failed" and body["error"] == {"code": "page_limit", "message": "the file has more than 50 pages"}
    # upload path: the page count comes from the PDF itself (plain and locked), so nothing is stored and no job is queued
    policy = limited_policy(3)
    with system(tmp_path / "u", policy=policy) as (client, store, registry, ocr_bodies):
        r = upload(client, make_pdf(5))
        body = assert_error(r, 422, "page_limit")
        assert "5 pages" in body["message"] and "3" in body["message"]
        locked = upload(client, make_pdf(5, PASSWORD), password=PASSWORD)
        assert_error(locked, 422, "page_limit")
        assert client.get("/jobs", headers=A).json() == [] and stored_files(tmp_path / "u") == []
        assert upload(client, make_pdf(3)).status_code == 200  # exactly at the limit is fine
        assert policy.asked[-1]["pages"] == 3


def test_page_limit_at_upload_keeps_the_demo_policy_rule_and_burns_no_scan(tmp_path):
    with contextlib.ExitStack() as stack:
        policy = stack.enter_context(serve_in_thread(create_demo_policy(str(tmp_path / "policy.db"))))
        (tmp_path / "modules.yaml").write_text(f"modules:\n  policy: {policy}\n", encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "modules.yaml"), tokens=TOKENS, dev_login=True, rate_limit_jobs_per_min=0)
        with TestClient(create_app(config)) as client:
            for _ in range(3):
                assert_error(upload(client, make_pdf(MAX_PAGES + 1), headers=DEMO), 422, "page_limit")
            assert [upload(client, make_pdf(3), headers=DEMO).status_code for _ in range(LIFETIME_SCANS + 1)] == [200] * LIFETIME_SCANS + [402]


def test_a_pdf_over_the_hard_ceiling_or_a_decompression_bomb_is_a_clean_422_before_authorize(tmp_path):
    policy = limited_policy(100)
    with system(tmp_path, policy=policy) as (client, store, registry, ocr_bodies):
        too_long = assert_error(upload(client, make_pdf(51)), 422, "page_limit")
        assert "51 pages" in too_long["message"]
        assert_error(upload(client, make_pdf(51, PASSWORD), password=PASSWORD), 422, "page_limit")
        assert_error(upload(client, objstm_bomb_pdf()), 422, "pdf_too_complex")
        assert policy.asked == [] and ocr_bodies == [] and client.get("/jobs", headers=A).json() == [] and stored_files(tmp_path) == []
        assert upload(client, make_pdf(50)).status_code == 200


def test_a_policy_denial_gets_a_clear_message(tmp_path):
    policy = create_stub("policy")
    answer = {}

    @policy.middleware("http")
    async def decide(request, call_next):
        if request.url.path == "/authorize":
            return JSONResponse(answer)
        return await call_next(request)

    cases = [({"allow": False, "reason": "trial_exhausted", "limits": {"pages_left": 2}}, make_pdf(3), 402, "This file has 3 pages but you have 2 pages left."),
             ({"allow": False, "reason": "trial_exhausted", "limits": {"pages_left": 1}}, make_pdf(3), 402, "This file has 3 pages but you have 1 page left."),
             ({"allow": False, "reason": "trial_exhausted", "limits": {"pages_left": 0}}, b"\xff\xd8\xff image", 402, "You have no pages left."),
             ({"allow": False, "reason": "trial_exhausted", "limits": {"max_pages": 5}}, make_pdf(1), 402,
              "You have used all of your free scans, or this network has reached today's limit.")]
    with system(tmp_path, policy=policy) as (client, store, registry, _):
        for body, data, status, message in cases:
            answer.clear(), answer.update(body)
            assert assert_error(upload(client, data, name="f.pdf" if data.startswith(b"%PDF") else "f.jpg"), status, "trial_exhausted")["message"] == message
        answer.clear(), answer.update({"allow": False, "reason": "policy_unavailable", "limits": {}})
        down = upload(client, make_pdf(1)).json()
        assert down["code"] == "policy_unavailable" and "not allowed" not in down["message"]


def test_no_policy_means_no_page_ceiling_at_upload(tmp_path):
    with system(tmp_path) as (client, store, registry, _):
        assert upload(client, make_pdf(8)).status_code == 200
