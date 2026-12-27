"""Pipeline runner and worker (Task B3): three steps over contract stubs, retry only `retryable`, a dead module fails
the job and keeps the file, the worker carries on."""
import contextlib
import sqlcipher3

import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from contracts.stubs import create_stub, serve_in_thread
from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config
from core.pipeline import PipelineError, Step, run_pipeline
from core.registry import load_registry
from core.results import JobResult
from core.store import Store
from core.worker import run_once

ORIGIN = "http://localhost:3000"
TOKENS = {"token-a": ("tenant-a", "a@local"), "token-b": ("tenant-b", "b@local")}
A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}
PDF = b"%PDF-1.4 test"


def flaky(app, path: str, fail_times: int, retryable: bool):
    """Make the stub answer `path` with an error `fail_times` times before it behaves; returns the call counter."""
    calls = {"n": 0}

    @app.middleware("http")
    async def maybe_fail(request, call_next):
        if request.url.path == path:
            calls["n"] += 1
            if calls["n"] <= fail_times:
                return JSONResponse({"code": "busy" if retryable else "bad", "message": "try again", "retryable": retryable}, status_code=503)
        return await call_next(request)

    return calls


@contextlib.contextmanager
def system(tmp_path, ocr_app=None, document_app=None):
    """Stub ocr, document and export modules, a registry with a `table` pipeline, a core app on one data dir."""
    with serve_in_thread(ocr_app or create_stub("ocr")) as ocr, serve_in_thread(document_app or create_stub("document")) as doc, \
            serve_in_thread(create_stub("export")) as export:
        yaml = tmp_path / "modules.yaml"
        yaml.write_text(f"modules:\n  ocr: {ocr}\n  document.table: {doc}\n  export: {export}\n"
                        "pipelines:\n  table: [ocr, document.table, export]\n", encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(yaml), tokens=TOKENS, dev_login=True)
        with TestClient(create_app(config)) as client:
            yield client, client.app.state.store, client.app.state.registry


def work(store, registry, **kw):
    sleeps = []
    ran = run_once(store, registry, sleep=sleeps.append, backoff=0.01, **kw)
    return ran, sleeps


def new_job(store, data=PDF, tenant="tenant-a"):
    return store.create_job(tenant, "u@local", "statement.pdf", data)


def test_three_step_pipeline_over_stubs_produces_result(tmp_path):
    with system(tmp_path) as (client, store, registry):
        job = new_job(store)
        assert work(store, registry)[0] is True
        assert store.get_job("tenant-a", job.id).status == "done"
        result = store.get_result("tenant-a", job.id)
        assert result.revision == 1 and result.edited_by_user is False
        assert result.columns == [{"field": "c1", "header": "Hello"}]  # the document stub's reading of the ocr stub's one block
        assert result.rows == []
        assert [c["id"] for c in result.checks] == ["not-empty"]
        body = client.get(f"/jobs/{job.id}/result", headers=A).json()
        assert body == {"revision": 1, "edited_by_user": False, "columns": result.columns, "rows": [], "checks": result.checks, "details": []}


def test_non_retryable_error_fails_job_once(tmp_path):
    ocr = create_stub("ocr")
    calls = flaky(ocr, "/extract", fail_times=99, retryable=False)
    with system(tmp_path, ocr_app=ocr) as (_, store, registry):
        job = new_job(store)
        ran, sleeps = work(store, registry)
        failed = store.get_job("tenant-a", job.id)
        assert ran and failed.status == "failed" and failed.error_code == "bad"
        assert calls["n"] == 1 and sleeps == []
        assert store.get_result("tenant-a", job.id) is None


def test_retryable_error_retries_then_succeeds(tmp_path):
    ocr = create_stub("ocr")
    calls = flaky(ocr, "/extract", fail_times=2, retryable=True)
    with system(tmp_path, ocr_app=ocr) as (_, store, registry):
        job = new_job(store)
        _, sleeps = work(store, registry)
        assert store.get_job("tenant-a", job.id).status == "done"
        assert calls["n"] == 3 and len(sleeps) == 2


def test_retryable_error_gives_up_after_bounded_attempts(tmp_path):
    ocr = create_stub("ocr")
    calls = flaky(ocr, "/extract", fail_times=99, retryable=True)
    with system(tmp_path, ocr_app=ocr) as (_, store, registry):
        job = new_job(store)
        work(store, registry)
        failed = store.get_job("tenant-a", job.id)
        assert failed.status == "failed" and failed.error_code == "busy"
        assert calls["n"] == 3  # default attempts


def test_module_down_fails_job_with_message_and_keeps_file(tmp_path):
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        registry.modules["ocr"] = "http://127.0.0.1:9"  # nothing listens here: the module is down
        assert work(store, registry)[0] is True
        failed = store.get_job("tenant-a", job.id)
        assert failed.status == "failed" and failed.error_code == "module_unavailable"
        assert "ocr" in failed.error_message and "not reachable" in failed.error_message
        assert store.read_file("tenant-a", job.id) == PDF  # Review Focus 1: no file lost


def test_module_dying_mid_job_fails_job_and_keeps_file(tmp_path):
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        steps = [Step("ocr", "ocr", "http://127.0.0.1:9")]  # passed the health check, then died
        with pytest.raises(PipelineError) as e:
            run_pipeline(job, steps, PDF, sleep=lambda s: None)
        assert e.value.code == "module_unavailable" and "ocr" in e.value.message
        assert store.read_file("tenant-a", job.id) == PDF


def test_worker_continues_after_failed_job(tmp_path):
    with system(tmp_path) as (_, store, registry):
        bad = new_job(store, data=b"not a pdf at all")  # the ocr stub answers corrupt_file
        good = new_job(store)
        assert work(store, registry)[0] and work(store, registry)[0]
        assert store.get_job("tenant-a", bad.id).status == "failed"
        assert store.get_job("tenant-a", bad.id).error_code == "corrupt_file"
        assert store.get_job("tenant-a", good.id).status == "done"
        assert work(store, registry)[0] is False  # queue empty


def test_unexpected_crash_fails_the_job_and_the_worker_survives(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret statement text")

    monkeypatch.setattr("core.worker.run_pipeline", boom)
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        assert work(store, registry)[0] is True
        failed = store.get_job("tenant-a", job.id)
        assert failed.status == "failed" and failed.error_code == "internal_error"
        assert "secret" not in failed.error_message  # no content in what the user or the log sees


def _delete_after(monkeypatch, target, name):
    """Wrap `target.name` so the job is deleted right after the call returns (a user's delete landing at that stage)."""
    real = getattr(target, name)

    def wrapped(*a, **k):
        out = real(*a, **k)
        wrapped.store.delete_job("tenant-a", wrapped.job_id)
        return out

    monkeypatch.setattr(target, name, wrapped)
    return wrapped


@pytest.mark.parametrize("stage", ["claimed", "input_read", "pipeline", "saved", "reading_result_to_index", "finished"])
def test_delete_while_processing_ends_quietly_and_leaves_nothing(tmp_path, monkeypatch, caplog, stage):
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        hook = {"claimed": (store, "claim_next_job"), "input_read": (store, "read_input"), "pipeline": ("core.worker", "run_pipeline"),
                "saved": (store, "save_result"), "reading_result_to_index": (store, "get_result"), "finished": (store, "finish_job")}[stage]
        target = hook[0] if not isinstance(hook[0], str) else __import__(hook[0], fromlist=["x"])
        wrapped = _delete_after(monkeypatch, target, hook[1])
        wrapped.store, wrapped.job_id = store, job.id
        with caplog.at_level("INFO"):
            assert work(store, registry)[0] is True
        assert "crashed" not in caplog.text
        monkeypatch.undo()
        with store._db() as db:
            left = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("jobs", "results", "images", "search_index")}
        assert left == {"jobs": 0, "results": 0, "images": 0, "search_index": 0}
        assert not [p for p in store.files_dir.rglob("*") if p.is_file()]
        later = new_job(store)  # the worker is alive and the queue moves on
        assert work(store, registry)[0] is True and store.get_job("tenant-a", later.id).status == "done"


def test_result_endpoint_is_tenant_scoped_and_409_until_done(tmp_path):
    with system(tmp_path) as (client, store, registry):
        job = new_job(store)
        r = client.get(f"/jobs/{job.id}/result", headers=A)
        assert r.status_code == 409 and r.json()["code"] == "not_ready" and r.json()["retryable"] is True
        work(store, registry)
        assert client.get(f"/jobs/{job.id}/result", headers=A).status_code == 200
        other = client.get(f"/jobs/{job.id}/result", headers=B)
        assert other.status_code == 404 and other.json()["code"] == "not_found"
        assert client.get(f"/jobs/{job.id}/result?revision=2", headers=A).status_code == 404
        assert client.get(f"/jobs/{job.id}/result").status_code == 401


def test_result_of_failed_job_is_409_job_failed(tmp_path):
    with system(tmp_path) as (client, store, registry):
        job = new_job(store, data=b"garbage")
        work(store, registry)
        r = client.get(f"/jobs/{job.id}/result", headers=A)
        assert r.status_code == 409 and r.json()["code"] == "job_failed" and r.json()["retryable"] is False


def test_revision_1_is_never_overwritten(tmp_path):
    store = Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)
    job = new_job(store)
    store.save_result("tenant-a", job.id, JobResult([{"field": "a", "header": "A"}], [{"a": 1}], []))
    with pytest.raises(sqlcipher3.IntegrityError):
        store.save_result("tenant-a", job.id, JobResult([], [], []))
    assert store.get_result("tenant-a", job.id).rows == [{"a": 1}]
    assert store.get_result("tenant-b", job.id) is None
    store.save_result("tenant-a", job.id, JobResult([{"field": "a", "header": "A"}], [{"a": 2}], [], revision=2, edited_by_user=True))
    assert store.get_result("tenant-a", job.id).revision == 2
    assert store.get_result("tenant-a", job.id, revision=1).rows == [{"a": 1}]
    assert store.delete_job("tenant-a", job.id) and store.get_result("tenant-a", job.id) is None


def test_a_module_that_comes_back_within_the_wait_does_not_fail_the_job(tmp_path):
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        up = registry.modules["ocr"]
        registry.modules["ocr"] = "http://127.0.0.1:9"  # restarting
        pauses = []

        def sleep(seconds):
            pauses.append(seconds)
            registry.modules["ocr"] = up

        assert run_once(store, registry, sleep=sleep, backoff=0.01) is True
        assert pauses == [5] and store.get_job("tenant-a", job.id).status == "done"


def test_a_module_that_stays_down_fails_the_job_after_about_two_minutes_with_one_release(tmp_path, monkeypatch):
    released = []
    monkeypatch.setattr("core.worker.release_policy_hold", lambda registry, job: released.append(job.id))
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        registry.modules["ocr"] = "http://127.0.0.1:9"
        _, sleeps = work(store, registry)
        failed = store.get_job("tenant-a", job.id)
        assert failed.status == "failed" and failed.error_code == "module_unavailable" and "not reachable" in failed.error_message
        assert 100 <= sum(sleeps) <= 120 and released == [job.id]


def test_a_job_deleted_while_it_waits_for_a_module_is_dropped_with_one_release(tmp_path, monkeypatch):
    released = []
    monkeypatch.setattr("core.worker.release_policy_hold", lambda registry, job: released.append(job.id))
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        registry.modules["ocr"] = "http://127.0.0.1:9"
        pauses = []

        def sleep(seconds):
            pauses.append(seconds)
            store.delete_job("tenant-a", job.id)

        run_once(store, registry, sleep=sleep, backoff=0.01)
        assert pauses == [5] and store.get_job("tenant-a", job.id) is None and released == [job.id]


def test_a_timeout_is_not_waited_for(tmp_path, monkeypatch):
    import httpx

    def slow(*args, **kwargs):
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr("core.pipeline.httpx.stream", slow)
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        _, sleeps = work(store, registry)
        assert store.get_job("tenant-a", job.id).error_code == "module_timeout" and sleeps == []


def drop_connections(monkeypatch, times: int | None):
    """The OCR step's connection is lost after the file was sent, `times` times (None: always); returns the send counter."""
    import httpx
    real, sends = httpx.stream, {"n": 0}

    def stream(method, url, **kwargs):
        if url.endswith("/extract"):
            sends["n"] += 1
            if times is None or sends["n"] <= times:
                raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
        return real(method, url, **kwargs)

    monkeypatch.setattr("core.pipeline.httpx.stream", stream)
    return sends


def test_a_file_that_kills_a_module_is_sent_twice_at_most_then_fails_the_job(tmp_path, monkeypatch):
    """Audit finding 18: a connection lost after the file went out is not retried for two minutes; the second loss ends it."""
    released = []
    monkeypatch.setattr("core.worker.release_policy_hold", lambda registry, job: released.append(job.id))
    sends = drop_connections(monkeypatch, times=None)
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        _, sleeps = work(store, registry)
        failed = store.get_job("tenant-a", job.id)
        assert failed.status == "failed" and failed.error_code == "module_crashed"
        assert sends["n"] == 2 and sum(sleeps) <= 5 and released == [job.id]
        assert "ocr" not in failed.error_message.lower() and "was not tried again" in failed.error_message
        assert store.read_file("tenant-a", job.id) == PDF


def test_a_brief_restart_unrelated_to_the_file_does_not_fail_the_job(tmp_path, monkeypatch):
    sends = drop_connections(monkeypatch, times=1)  # the module restarted once while it held the file
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        work(store, registry)
        assert store.get_job("tenant-a", job.id).status == "done" and sends["n"] == 2


def test_a_module_answer_over_the_byte_limit_fails_the_job_once(tmp_path):
    """The answer is read as it arrives; past `max_bytes` the job fails at once (no retry, no wait) and the file is kept."""
    ocr = create_stub("ocr")
    calls = flaky(ocr, "/extract", 0, False)
    with system(tmp_path, ocr_app=ocr) as (_, store, registry):
        job = new_job(store)
        _, sleeps = work(store, registry, max_bytes=50)
        failed = store.get_job("tenant-a", job.id)
        assert failed.status == "failed" and failed.error_code == "module_response_too_large" and "more data than can be read" in failed.error_message
        assert calls["n"] == 1 and sleeps == [] and store.read_file("tenant-a", job.id) == PDF
        job2 = new_job(store)
        work(store, registry)  # the default limit (12 MB) reads an ordinary answer
        assert store.get_job("tenant-a", job2.id).status == "done"


def test_a_module_that_is_down_is_still_waited_for_without_blaming_the_file(tmp_path):
    """Refused connections never carried the file: they do not count as a crash, however many there are (existing wait)."""
    with system(tmp_path) as (_, store, registry):
        job = new_job(store)
        registry.modules["ocr"] = "http://127.0.0.1:9"
        _, sleeps = work(store, registry)
        assert store.get_job("tenant-a", job.id).error_code == "module_unavailable" and len(sleeps) == 6
