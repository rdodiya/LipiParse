"""The store keeps a document's details with each result revision and its pictures once per document."""
import pytest

from core.results import JobResult
from core.store import Store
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
