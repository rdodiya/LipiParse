"""Result revisions (Task B9): `PATCH /jobs/{id}/result {base_revision, rows}` adds revision N+1 on top of the latest,
never touches earlier ones, recomputes checks through the document module, re-indexes search, and is atomic."""
import asyncio
import contextlib
import csv
import io
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from contracts.stubs import serve_in_thread
from tests.jobstate import finish
from tests.keys import FILE_KEY
from core import results
from core.app import create_app
from core.config import Config
from core.results import JobResult
from core.search import reindex
from modules.doc_table.app import create_app as create_document
from modules.export_xlsx.app import create_app as create_export

ORIGIN = "http://localhost:3000"
TOKENS = {"token-a": ("tenant-a", "a@local"), "token-b": ("tenant-b", "b@local")}
A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}
JSON = {"Content-Type": "application/json"}
COLUMNS = [{"field": "date", "header": "Date"}, {"field": "narration", "header": "Narration"}, {"field": "amount", "header": "Amount"}]
ROWS = [{"date": "01/04/2026", "narration": "Rent paid", "amount": "1,000.00"},
        {"date": "02/04/2026", "narration": "Salary received", "amount": 2000}]
EDITED = [{"date": "01/04/2026", "narration": "Lease paid", "amount": "1,000.00"},
          {"date": "02/04/2026", "narration": "Salary received", "amount": 2000}]
PDF = b"%PDF-1.4 original bytes"


@contextlib.contextmanager
def system(tmp_path, document=None, pipelines=True):
    """The real doc_table and export modules (or `document`), a core app; yields (client, store, app)."""
    with contextlib.ExitStack() as stack:
        doc = stack.enter_context(serve_in_thread(document or create_document()))
        export = stack.enter_context(serve_in_thread(create_export()))
        yaml = f"modules:\n  document.table: {doc}\n  export: {export}\n"
        if pipelines:
            yaml += "pipelines:\n  table: [document.table, export]\n"
        (tmp_path / "modules.yaml").write_text(yaml, encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "modules.yaml"), tokens=TOKENS, dev_login=True)
        with TestClient(create_app(config)) as client:
            yield client, client.app.state.store, client.app


def done_job(store, tenant="tenant-a", user="a@local", name="statement.pdf", rows=ROWS, details=()):
    job = store.create_job(tenant, user, name, PDF)
    store.save_result(tenant, job.id, JobResult(COLUMNS, rows, [{"id": "original", "ok": True, "message": "from OCR"}], details=list(details)))
    finish(store, job.id, "done")
    reindex(store, tenant, job.id)
    return job


def patch(client, job, base, rows, headers=A, **extra):
    return client.patch(f"/jobs/{job.id}/result", json={"base_revision": base, "rows": rows, **extra}, headers=headers)


def revisions(store, job) -> list[int]:
    with store._db() as db:
        return [r[0] for r in db.execute("SELECT revision FROM results WHERE job_id = ? ORDER BY revision", (job.id,))]


def search_texts(store, job) -> set[str]:
    with store._db() as db:
        return {r[0] for r in db.execute("SELECT text FROM search_index WHERE job_id = ?", (job.id,))}


def hits(client, q, headers=A):
    return client.get("/search", params={"q": q}, headers=headers).json()


# ---- the happy path and the plan's named tests -------------------------------------------------------------------------

def test_patch_creates_revision_2_and_keeps_1(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        r = patch(client, job, 1, EDITED)
        assert r.status_code == 200
        body = r.json()
        assert set(body) == {"revision", "edited_by_user", "columns", "rows", "checks", "details"}  # what frontend/lib/results.ts JobResult reads
        assert body["revision"] == 2 and body["rows"] == EDITED and body["columns"] == COLUMNS
        assert revisions(store, job) == [1, 2]
        first = client.get(f"/jobs/{job.id}/result?revision=1", headers=A).json()
        assert first == {"revision": 1, "edited_by_user": False, "columns": COLUMNS, "rows": ROWS,
                         "checks": [{"id": "original", "ok": True, "message": "from OCR"}], "details": []}
        assert client.get(f"/jobs/{job.id}/result", headers=A).json() == body  # the latest is revision 2
        assert client.get(f"/jobs/{job.id}/result?revision=2", headers=A).json() == body


def test_stale_base_revision_is_409_stale_revision(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        assert patch(client, job, 1, EDITED).status_code == 200
        for base in (1, 3):  # behind the latest, and ahead of it
            r = patch(client, job, base, ROWS)
            assert r.status_code == 409
            assert r.json() == {"code": "stale_revision", "message": r.json()["message"], "retryable": False}
            assert "reload" in r.json()["message"].lower()
        assert revisions(store, job) == [1, 2]
        assert client.get(f"/jobs/{job.id}/result", headers=A).json()["rows"] == EDITED
        assert patch(client, job, 2, ROWS).json()["revision"] == 3  # the right base works


def test_export_renders_latest_revision(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        patch(client, job, 1, EDITED)
        r = client.get(f"/jobs/{job.id}/export?format=csv", headers=A)
        assert r.status_code == 200
        rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"), newline="")))
        assert rows[0] == ["Date", "Narration", "Amount"] and rows[1][1] == "Lease paid"
        assert "Rent paid" not in r.text
        assert client.get(f"/jobs/{job.id}/result?revision=1", headers=A).json()["rows"][0]["narration"] == "Rent paid"  # the OCR output stays


def test_edited_by_user_true_after_patch(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        assert client.get(f"/jobs/{job.id}/result", headers=A).json()["edited_by_user"] is False
        assert patch(client, job, 1, EDITED).json()["edited_by_user"] is True
        assert client.get(f"/jobs/{job.id}/result", headers=A).json()["edited_by_user"] is True
        assert client.get(f"/jobs/{job.id}/result?revision=1", headers=A).json()["edited_by_user"] is False
        assert client.get(f"/jobs/{job.id}/result?revision=2", headers=A).json()["edited_by_user"] is True


def test_job_flag_edited_by_user_follows_latest_revision(tmp_path):
    with system(tmp_path) as (client, store, _):
        untouched, edited = done_job(store), done_job(store)
        patch(client, edited, 1, EDITED)
        assert client.get(f"/jobs/{untouched.id}", headers=A).json()["edited_by_user"] is False
        assert client.get(f"/jobs/{edited.id}", headers=A).json()["edited_by_user"] is True
        listing = {j["id"]: j["edited_by_user"] for j in client.get("/jobs", headers=A).json()}
        assert listing == {untouched.id: False, edited.id: True}


def test_checks_are_recomputed_by_the_document_module(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        blank = [{"date": "", "narration": "  ", "amount": None}, *ROWS]
        checks = patch(client, job, 1, blank).json()["checks"]
        failed = [c for c in checks if not c["ok"]]
        assert [c["id"] for c in failed] == ["blank_row-1"] and failed[0]["row"] == 0
        assert [c["id"] for c in client.get(f"/jobs/{job.id}/result?revision=1", headers=A).json()["checks"]] == ["original"]  # rev 1 keeps its own


def test_restoring_revision_1_rows_is_a_new_revision(tmp_path):
    with system(tmp_path) as (client, store, _):  # the frontend's "revert": GET revision 1, PATCH its rows on the latest
        job = done_job(store)
        patch(client, job, 1, EDITED)
        original = client.get(f"/jobs/{job.id}/result?revision=1", headers=A).json()
        r = patch(client, job, 2, original["rows"])
        assert r.json()["revision"] == 3 and r.json()["rows"] == ROWS and revisions(store, job) == [1, 2, 3]


def test_rows_may_omit_columns_the_document_module_flags_them(tmp_path):
    with system(tmp_path) as (client, store, _):  # an OCR table can be ragged, and restoring it must not 422
        job = done_job(store)
        r = patch(client, job, 1, [{"date": "01/04/2026"}])
        assert r.status_code == 200 and any(c["id"] == "ragged_row-1" and not c["ok"] for c in r.json()["checks"])


# ---- who and when -----------------------------------------------------------------------------------------------------

def test_patch_other_tenant_is_404_and_saves_nothing(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        r = patch(client, job, 1, EDITED, headers=B)
        assert r.status_code == 404 and r.json()["code"] == "not_found"
        assert patch(client, job, 1, EDITED, headers={}).status_code == 401
        assert revisions(store, job) == [1] and search_texts(store, job) == {"statement.pdf", "01/04/2026 | Rent paid | 1,000.00", "02/04/2026 | Salary received | 2000"}


def test_patch_unknown_job_is_404(tmp_path):
    with system(tmp_path) as (client, store, _):
        assert client.patch("/jobs/nope/result", json={"base_revision": 1, "rows": []}, headers=A).status_code == 404


def test_patch_before_done_is_409_not_ready_and_failed_is_job_failed(tmp_path):
    with system(tmp_path) as (client, store, _):
        queued = store.create_job("tenant-a", "a@local", "q.pdf", PDF)
        r = client.patch(f"/jobs/{queued.id}/result", json={"base_revision": 1, "rows": []}, headers=A)
        assert r.status_code == 409 and r.json() == {"code": "not_ready", "message": r.json()["message"], "retryable": True}
        failed = store.create_job("tenant-a", "a@local", "f.pdf", PDF)
        finish(store, failed.id, "failed", "module_error", "ocr broke")
        r = client.patch(f"/jobs/{failed.id}/result", json={"base_revision": 1, "rows": []}, headers=A)
        assert r.status_code == 409 and r.json()["code"] == "job_failed" and r.json()["retryable"] is False


def test_patch_does_not_change_the_original_file(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        before = client.get(f"/jobs/{job.id}/file", headers=A)
        patch(client, job, 1, EDITED)
        after = client.get(f"/jobs/{job.id}/file", headers=A)
        assert before.content == after.content == PDF and before.headers["content-disposition"] == after.headers["content-disposition"]
        assert store.read_file("tenant-a", job.id) == PDF


# ---- strict validation: 422 invalid_request, nothing saved, never a 500 ------------------------------------------------

def body(**over):
    return {"base_revision": 1, "rows": ROWS, **over}


BAD_BODIES = {
    "not json": b"{nope",
    "empty": b"",
    "not utf-8": b"\xff\xfe",
    "an array": b"[]",
    "a string": b'"x"',
    "null": b"null",
    "no base": b'{"rows": []}',
    "no rows": b'{"base_revision": 1}',
    "base 0": b'{"base_revision": 0, "rows": []}',
    "base negative": b'{"base_revision": -1, "rows": []}',
    "base string": b'{"base_revision": "1", "rows": []}',
    "base float": b'{"base_revision": 1.0, "rows": []}',
    "base bool": b'{"base_revision": true, "rows": []}',
    "base null": b'{"base_revision": null, "rows": []}',
    "base huge": b'{"base_revision": 1e400, "rows": []}',
    "rows object": b'{"base_revision": 1, "rows": {}}',
    "rows null": b'{"base_revision": 1, "rows": null}',
    "row is a list": b'{"base_revision": 1, "rows": [[1]]}',
    "row is null": b'{"base_revision": 1, "rows": [null]}',
    "unknown top-level key": b'{"base_revision": 1, "rows": [], "extra": 1}',
    "columns are not editable": b'{"base_revision": 1, "rows": [], "columns": []}',
    "unknown field in a row": b'{"base_revision": 1, "rows": [{"date": "x", "balance": "1"}]}',
    "bool cell": b'{"base_revision": 1, "rows": [{"date": true}]}',
    "list cell": b'{"base_revision": 1, "rows": [{"date": ["x"]}]}',
    "object cell": b'{"base_revision": 1, "rows": [{"date": {"a": 1}}]}',
    "NaN cell": b'{"base_revision": 1, "rows": [{"amount": NaN}]}',
    "Infinity cell": b'{"base_revision": 1, "rows": [{"amount": Infinity}]}',
    "overflow cell": b'{"base_revision": 1, "rows": [{"amount": 1e999}]}',
    "deeply nested": b"[" * 100000 + b"]" * 100000,
}


@pytest.mark.parametrize("raw", BAD_BODIES.values(), ids=BAD_BODIES.keys())
def test_invalid_bodies_are_422_invalid_request_and_save_nothing(tmp_path, raw):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        r = client.patch(f"/jobs/{job.id}/result", content=raw, headers={**A, **JSON})
        assert r.status_code == 422 and r.json() == {"code": "invalid_request", "message": r.json()["message"], "retryable": False}
        assert revisions(store, job) == [1]


def test_ceilings_are_422(tmp_path, monkeypatch):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        monkeypatch.setattr(results, "MAX_ROWS", 2)
        assert patch(client, job, 1, ROWS).status_code == 200  # exactly at the ceiling is fine
        assert patch(client, job, 2, ROWS + ROWS[:1]).status_code == 422
        monkeypatch.setattr(results, "MAX_ROWS", 100)
        monkeypatch.setattr(results, "MAX_CELLS", 5)
        assert patch(client, job, 2, ROWS).status_code == 422  # 6 cells
        monkeypatch.setattr(results, "MAX_CELLS", 6)
        monkeypatch.setattr(results, "MAX_CELL_CHARS", 8)
        assert patch(client, job, 2, ROWS).status_code == 422  # "Salary received" is longer
        monkeypatch.setattr(results, "MAX_CELL_CHARS", 100)
        monkeypatch.setattr(results, "MAX_BODY", 20)
        r = patch(client, job, 2, ROWS)
        assert r.status_code == 422 and r.json()["code"] == "invalid_request"
        assert revisions(store, job) == [1, 2]


def test_invalid_rows_do_not_call_the_document_module(tmp_path, monkeypatch):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        monkeypatch.setattr(httpx, "stream", lambda *a, **k: pytest.fail("the module was called"))
        assert client.patch(f"/jobs/{job.id}/result", content=b'{"base_revision": 1, "rows": [{"nope": 1}]}', headers={**A, **JSON}).status_code == 422


def test_unicode_cells_survive(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        rows = [{"date": "૦૭/૦૪/૨૦૨૬", "narration": "ભાડું ચૂકવ્યું", "amount": "वेतन 2,13,530.00"}]
        assert patch(client, job, 1, rows).json()["rows"] == rows
        assert client.get(f"/jobs/{job.id}/result", headers=A).json()["rows"] == rows
        assert [h["row"] for h in hits(client, "ભાડું")] == [0]


# ---- document details are editable with the revision ---------------------------------------------------------------------

DETAILS = [{"label": "Account Name", "value": "Mr. A B Example", "place": "before"},
           {"label": "Computer generated statement.", "value": "", "place": "after"}]
EDITED_DETAILS = [{"label": "Account Name", "value": "Mrs. C D Sample", "place": "before"},
                  {"label": "ખાતા નંબર", "value": "१२३४", "place": "before"}]


def test_absent_details_keep_the_stored_ones(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store, details=DETAILS)
        assert patch(client, job, 1, EDITED).json()["details"] == DETAILS  # an old client sends rows only


def test_details_replace_the_stored_ones_in_the_new_revision_only(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store, details=DETAILS)
        r = patch(client, job, 1, EDITED, details=EDITED_DETAILS)
        assert r.status_code == 200 and r.json()["details"] == EDITED_DETAILS and r.json()["revision"] == 2
        assert client.get(f"/jobs/{job.id}/result", headers=A).json()["details"] == EDITED_DETAILS
        assert client.get(f"/jobs/{job.id}/result?revision=1", headers=A).json()["details"] == DETAILS  # the OCR output stays
        assert patch(client, job, 2, EDITED, details=[]).json()["details"] == []  # all of them can be removed


def test_a_details_only_edit_is_a_new_revision(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store, details=DETAILS)
        r = patch(client, job, 1, ROWS, details=EDITED_DETAILS)  # rows exactly as stored
        assert r.status_code == 200 and r.json()["revision"] == 2 and r.json()["edited_by_user"] is True and r.json()["rows"] == ROWS
        assert revisions(store, job) == [1, 2]
        assert patch(client, job, 1, ROWS, details=DETAILS).status_code == 409  # stale as for rows


def test_edited_details_reach_the_excel_export(tmp_path):
    from openpyxl import load_workbook
    with system(tmp_path) as (client, store, _):
        job = done_job(store, details=DETAILS)
        patch(client, job, 1, ROWS, details=EDITED_DETAILS)
        ws = load_workbook(io.BytesIO(client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A).content)).active
        cells = {c.value for row in ws.iter_rows() for c in row}
        assert "Mrs. C D Sample" in cells and "ખાતા નંબર" in cells and "Mr. A B Example" not in cells


def test_details_are_not_searched(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store, details=DETAILS)
        patch(client, job, 1, EDITED, details=EDITED_DETAILS)
        assert hits(client, "Sample") == [] and hits(client, "Mrs") == []  # the index holds rows and the job name only


GOOD = {"label": "a", "value": "b", "place": "before"}
BAD_DETAILS = {
    "not a list": {},
    "null": None,
    "item is a string": ["a"],
    "item is null": [None],
    "no label": [{"value": "b", "place": "before"}],
    "no value": [{"label": "a", "place": "before"}],
    "no place": [{"label": "a", "value": "b"}],
    "label is a number": [{**GOOD, "label": 1}],
    "value is null": [{**GOOD, "value": None}],
    "place is unknown": [{**GOOD, "place": "middle"}],
    "place is not a string": [{**GOOD, "place": ["before"]}],
    "extra key": [{**GOOD, "extra": 1}],
    "label too long": [{**GOOD, "label": "x" * (results.MAX_DETAIL_CHARS + 1)}],
    "value too long": [{**GOOD, "value": "x" * (results.MAX_DETAIL_CHARS + 1)}],
    "too many": [GOOD] * (results.MAX_DETAILS + 1),
}


@pytest.mark.parametrize("details", BAD_DETAILS.values(), ids=BAD_DETAILS.keys())
def test_invalid_details_are_422_and_save_nothing(tmp_path, details):
    with system(tmp_path) as (client, store, _):
        job = done_job(store, details=DETAILS)
        r = patch(client, job, 1, ROWS, details=details)
        assert r.status_code == 422 and r.json() == {"code": "invalid_request", "message": r.json()["message"], "retryable": False}
        assert "detail" in r.json()["message"].lower() and "x" * 50 not in r.json()["message"]
        assert revisions(store, job) == [1]


def test_details_at_the_ceilings_are_saved(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        full = [{"label": "l" * results.MAX_DETAIL_CHARS, "value": "v" * results.MAX_DETAIL_CHARS, "place": "after"}] * results.MAX_DETAILS
        assert patch(client, job, 1, ROWS, details=full).status_code == 200


# ---- the document module is needed to save -----------------------------------------------------------------------------

def unreachable(*_, **__):
    raise httpx.ConnectError("connection refused")


def test_validate_module_down_saves_nothing(tmp_path, monkeypatch):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        indexed = search_texts(store, job)
        monkeypatch.setattr(httpx, "stream", unreachable)
        r = patch(client, job, 1, EDITED)
        assert r.status_code == 503 and r.json() == {"code": "module_unavailable", "message": r.json()["message"], "retryable": True}
        assert revisions(store, job) == [1] and search_texts(store, job) == indexed
        monkeypatch.undo()
        assert patch(client, job, 1, EDITED).status_code == 200  # the same edit goes through once the module is back


def test_no_document_module_configured_is_503_module_unavailable(tmp_path):
    with system(tmp_path, pipelines=False) as (client, store, _):
        job = done_job(store)
        r = patch(client, job, 1, EDITED)
        assert r.status_code == 503 and r.json()["code"] == "module_unavailable" and r.json()["retryable"] is True
        assert revisions(store, job) == [1]


def test_module_that_answers_nonsense_saves_nothing(tmp_path):
    app = create_document()

    @app.middleware("http")
    async def nonsense(request, call_next):
        from fastapi.responses import JSONResponse
        return JSONResponse({"checks": "none"}) if request.url.path == "/validate" else await call_next(request)

    with system(tmp_path, document=app) as (client, store, _):
        job = done_job(store)
        r = patch(client, job, 1, EDITED)
        assert r.status_code == 502 and r.json()["code"] == "module_error"
        assert revisions(store, job) == [1]


# ---- search ------------------------------------------------------------------------------------------------------------

def test_search_finds_edited_text_and_not_the_replaced_text(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        assert [h["row"] for h in hits(client, "Rent")] == [0] and hits(client, "Lease") == []
        patch(client, job, 1, EDITED)
        assert hits(client, "Rent") == []
        found = hits(client, "Lease")
        assert [(h["job_id"], h["row"], h["text"]) for h in found] == [(job.id, 0, "01/04/2026 | Lease paid | 1,000.00")]
        assert [h["row"] for h in hits(client, "Salary")] == [1]  # the untouched row is still found
        assert [h["row"] for h in hits(client, "statement")] == [None]  # and so is the job name
        assert hits(client, "Lease", headers=B) == []


def test_save_and_index_are_one_transaction(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        before = search_texts(store, job)
        with pytest.raises(Exception):  # an index row that cannot be written rolls the new revision back too
            store.save_result("tenant-a", job.id, JobResult(COLUMNS, EDITED, [], revision=2), search_rows=[(0, {"not": "text"})])
        assert revisions(store, job) == [1] and search_texts(store, job) == before
        store.save_result("tenant-a", job.id, JobResult(COLUMNS, EDITED, [], revision=2), search_rows=[(0, "Lease")])
        assert revisions(store, job) == [1, 2] and search_texts(store, job) == {"Lease"}


def test_save_result_of_a_deleted_job_saves_nothing(tmp_path):
    with system(tmp_path) as (client, store, _):
        job = done_job(store)
        store.delete_job("tenant-a", job.id)
        with pytest.raises(LookupError):
            store.save_result("tenant-a", job.id, JobResult(COLUMNS, EDITED, [], revision=2), search_rows=[(0, "ghost")])
        with store._db() as db:
            assert db.execute("SELECT count(*) FROM results WHERE job_id = ?", (job.id,)).fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM search_index WHERE job_id = ?", (job.id,)).fetchone()[0] == 0


# ---- two saves at once -------------------------------------------------------------------------------------------------

def test_concurrent_patches_with_the_same_base_exactly_one_wins(tmp_path):
    arrived = []
    document = create_document()

    @document.middleware("http")
    async def rendezvous(request, call_next):  # hold both /validate calls until both PATCHes are past the stale check
        if request.url.path == "/validate":
            arrived.append(1)
            for _ in range(100):
                if len(arrived) >= 2:
                    break
                await asyncio.sleep(0.05)
        return await call_next(request)

    with system(tmp_path, document=document) as (client, store, app):
        job = done_job(store)
        mine, theirs = [dict(EDITED[0], narration="Mine"), EDITED[1]], [dict(EDITED[0], narration="Theirs"), EDITED[1]]
        clients = [TestClient(app), TestClient(app)]
        with ThreadPoolExecutor(2) as pool:
            answers = list(pool.map(lambda args: patch(args[0], job, 1, args[1]), zip(clients, (mine, theirs))))
        assert sorted(a.status_code for a in answers) == [200, 409]
        loser = next(a for a in answers if a.status_code == 409)
        assert loser.json()["code"] == "stale_revision"
        assert revisions(store, job) == [1, 2]
        winner = next(a for a in answers if a.status_code == 200).json()
        assert client.get(f"/jobs/{job.id}/result", headers=A).json() == winner
        assert search_texts(store, job) == {"statement.pdf", f"01/04/2026 | {winner['rows'][0]['narration']} | 1,000.00", "02/04/2026 | Salary received | 2000"}
