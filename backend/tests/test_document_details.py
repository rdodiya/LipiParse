"""The store keeps a document's details with each result revision and its pictures once per document."""
import pytest

from core.results import JobResult
from core.store import Store
from tests.jobstate import finish
from tests.keys import FILE_KEY

COLUMNS = [{"field": "a", "header": "A"}]
ROWS = [{"a": "x"}]
DETAILS = [{"label": "Account Name", "value": "Mr. A B Example", "place": "before"}]
PNG = b"\x89PNG\r\n\x1a\n" + b"PICTURE-PIXELS-0123456789abcdef"  # the store does not parse images


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)


@pytest.fixture
def job(store):
    return store.create_job("t", "u", "a.pdf", b"x")


def test_details_are_saved_with_the_revision_and_served(store, job):
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], details=DETAILS))
    assert store.get_result("t", job.id).details == DETAILS
    assert store.get_result("t", job.id).to_dict()["details"] == DETAILS


def test_images_are_saved_once_and_not_in_the_result_body(store, job):
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], images=[{"page": 1, "format": "png", "data": PNG}]))
    assert store.get_images("t", job.id) == [{"page": 1, "format": "png", "data": PNG}]
    assert "images" not in store.get_result("t", job.id).to_dict()
    assert store.get_result("t", job.id).images is None


def test_a_later_revision_without_images_keeps_them(store, job):
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], images=[{"page": 1, "format": "png", "data": PNG}]))
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], revision=2, edited_by_user=True))
    assert store.get_images("t", job.id) == [{"page": 1, "format": "png", "data": PNG}]


def test_images_come_back_in_order_and_are_replaced_by_new_images(store, job):
    two = [{"page": 2, "format": "png", "data": b"two"}, {"page": 1, "format": "jpeg", "data": b"one"}]
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], images=two))
    assert store.get_images("t", job.id) == two
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], revision=2, images=[]))
    assert store.get_images("t", job.id) == []


def test_images_are_tenant_scoped(store, job):
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], images=[{"page": 1, "format": "png", "data": PNG}]))
    assert store.get_images("other", job.id) == []
    assert store.get_images("t", "no-such-job") == []


def test_images_are_deleted_with_the_job(store, job):
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], images=[{"page": 1, "format": "png", "data": PNG}]))
    assert store.delete_job("t", job.id)
    assert store.get_images("t", job.id) == []
    with store._db() as db:
        assert db.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 0


def test_old_result_bodies_without_details_still_load(store, job):
    with store._tx() as db:
        db.execute("INSERT INTO results VALUES (?, 1, ?, 'x')", (job.id, '{"columns": [], "rows": [], "checks": []}'))
    assert store.get_result("t", job.id).details == []


def test_details_and_images_are_not_readable_on_disk(tmp_path, store, job):
    with store._db() as held:  # held open, so core.db-wal still exists while we scan
        held.execute("SELECT count(*) FROM sqlite_master").fetchone()
        store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], details=DETAILS,
                                                 images=[{"page": 1, "format": "png", "data": PNG}]))
        raw = b"".join(p.read_bytes() for p in tmp_path.glob("core.db*"))
    assert b"Mr. A B Example" not in raw and PNG[8:40] not in raw


# ---- the pipeline carries details and pictures; an edit keeps them -------------------------------------------------
import base64
import contextlib
import json

from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from contracts.stubs import create_stub, serve_in_thread
from core import pipeline
from core.app import create_app
from core.config import Config
from modules.doc_table.app import create_app as create_doc_table
from tests.test_pipeline import A, PDF, new_job, system, work

IMAGE = {"page": 1, "format": "png", "data": PNG}


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def answering(app, path: str, answer, seen: list | None = None):
    """Make the stub answer `path` with `answer` (recording the JSON request bodies in `seen`)."""
    @app.middleware("http")
    async def reply(request, call_next):
        if request.url.path == path:
            if seen is not None:
                seen.append(json.loads(await request.body() or b"null"))
            return JSONResponse(answer)
        return await call_next(request)
    return app


PAGE = {"pages": [{"page": 1, "width": 200, "height": 200, "blocks": [{"text": "Hello", "bbox": [20, 88, 60, 100], "confidence": 0.99}]}]}
PARSED = {"columns": [{"field": "c1", "header": "Hello"}], "rows": [], "details": DETAILS}


def ocr_saying(**extra):
    return answering(create_stub("ocr"), "/extract", {**PAGE, **extra})


def test_pictures_are_stored_and_not_sent_to_the_document_module(tmp_path):
    seen = []
    ocr = ocr_saying(images=[{"page": 1, "bbox": [0, 0, 10, 10], "format": "png", "data": b64(PNG)}])
    with system(tmp_path, ocr, answering(create_stub("document"), "/parse", PARSED, seen)) as (client, store, registry):
        job = new_job(store)
        work(store, registry)
        assert seen and all("images" not in body["ocr"] and "images_skipped" not in body["ocr"] for body in seen)
        assert store.get_images("tenant-a", job.id) == [{"page": 1, "format": "png", "data": PNG}]
        assert client.get(f"/jobs/{job.id}/result", headers=A).json()["details"] == DETAILS


def test_skipped_pictures_are_a_check(tmp_path):
    with system(tmp_path, ocr_saying(images_skipped=3)) as (_, store, registry):
        job = new_job(store)
        work(store, registry)
        check = store.get_result("tenant-a", job.id).checks[-1]
        assert check["id"] == "images_skipped" and check["ok"] is False and check["message"].startswith("3 more pictures")


def test_malformed_images_and_details_are_dropped(tmp_path):
    ocr = ocr_saying(images=[{"page": 1, "format": "png", "data": "not base64!"}, "junk"])
    parsed = {**PARSED, "details": [{"label": 1}, {"label": "a", "value": "b", "place": "before"}]}
    with system(tmp_path, ocr, answering(create_stub("document"), "/parse", parsed)) as (_, store, registry):
        job = new_job(store)
        work(store, registry)
        assert store.get_job("tenant-a", job.id).status == "done"
        assert store.get_images("tenant-a", job.id) == []
        assert store.get_result("tenant-a", job.id).details == [{"label": "a", "value": "b", "place": "before"}]


def test_old_modules_without_the_new_fields_still_work(tmp_path):
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        work(store, registry)
        assert store.get_result("tenant-a", job.id).details == [] and store.get_images("tenant-a", job.id) == []


def test_clean_images_keeps_the_first_twenty_within_five_megabytes():
    def one(n):
        return {"page": 1, "format": "png", "data": b64(b"x" * n)}
    images, dropped = pipeline.clean_images([one(1)] * 25)
    assert len(images) == 20 and dropped == 5
    images, dropped = pipeline.clean_images([one(3 * 1024 * 1024), one(3 * 1024 * 1024), one(1)])
    assert len(images) == 1 and dropped == 2
    assert pipeline.clean_images("nope") == ([], 0) and pipeline.clean_images(None) == ([], 0)
    assert pipeline.clean_images([{**one(1), "page": 0}, {**one(1), "page": True}, {**one(1), "format": 1}]) == ([], 0)


def test_pictures_over_the_caps_become_a_check(tmp_path):
    ocr = ocr_saying(images=[{"page": 1, "bbox": [0, 0, 1, 1], "format": "png", "data": b64(PNG)}] * 22, images_skipped=1)
    with system(tmp_path, ocr) as (_, store, registry):
        job = new_job(store)
        work(store, registry)
        assert len(store.get_images("tenant-a", job.id)) == 20
        assert store.get_result("tenant-a", job.id).checks[-1]["message"].startswith("3 more pictures")  # 1 from the module, 2 from the core


@contextlib.contextmanager
def real_system(tmp_path):
    from modules.export_xlsx.app import create_app as create_export
    with serve_in_thread(create_doc_table()) as doc, serve_in_thread(create_export()) as export:
        (tmp_path / "modules.yaml").write_text(f"modules:\n  document.table: {doc}\n  export: {export}\npipelines:\n  table: [document.table, export]\n", encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin="http://localhost:3000", data_dir=str(tmp_path / "data"),
                        modules_file=str(tmp_path / "modules.yaml"), tokens={"token-a": ("tenant-a", "a@local")}, dev_login=True)
        with TestClient(create_app(config)) as client:
            yield client, client.app.state.store


def test_patch_keeps_details_and_images(tmp_path):
    with real_system(tmp_path) as (client, store):
        job = store.create_job("tenant-a", "a@local", "s.pdf", PDF)
        store.save_result("tenant-a", job.id, JobResult(COLUMNS, ROWS, [], details=DETAILS, images=[IMAGE]))
        finish(store, job.id, "done")
        r = client.patch(f"/jobs/{job.id}/result", json={"base_revision": 1, "rows": [{"a": "y"}]}, headers=A)
        body = r.json()
        assert r.status_code == 200 and body["revision"] == 2 and body["details"] == DETAILS
        assert client.get(f"/jobs/{job.id}/result", headers=A).json()["details"] == DETAILS
        assert store.get_images("tenant-a", job.id) == [IMAGE]
