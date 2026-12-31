"""`GET /me/plan` and the worker's usage report, with a stub policy module (no plans module needed).

The core asks the policy's optional `GET /balance` about the signed-in caller only, hands the frontend the three known
fields and nothing else, and answers `{}` whenever there is nothing to show. A failed job reports 0 pages so the policy
can release what it held (contracts/policy.yaml, usage)."""
import contextlib
import json

from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from contracts.stubs import create_stub, serve_in_thread
from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config
from core.worker import run_once

TOKENS = {"t-u1": ("demo", "u1@local"), "t-u2": ("other", "u2@local")}
H1, H2 = {"Authorization": "Bearer t-u1"}, {"Authorization": "Bearer t-u2"}


def policy_stub(balance=None, status=200):
    """A policy stub that answers /balance with `balance`; `seen` records the query of every /balance call and the body of
    every /usage call."""
    app, seen = create_stub("policy"), {"balance": [], "usage": []}

    @app.middleware("http")
    async def fixed(request, call_next):
        if request.url.path == "/balance":
            seen["balance"].append(dict(request.query_params))
            return JSONResponse(balance if balance is not None else {}, status_code=status)
        if request.url.path == "/usage":
            seen["usage"].append(json.loads(await request.body()))
        return await call_next(request)
    return app, seen


@contextlib.contextmanager
def core(tmp_path, modules: dict[str, str]):
    tmp_path.mkdir(parents=True, exist_ok=True)
    yaml = tmp_path / "modules.yaml"
    lines = "".join(f"  {k}: {v}\n" for k, v in modules.items())
    steps = [k for k in ("ocr", "document.table") if k in modules]
    yaml.write_text(f"modules:\n{lines}" + (f"pipelines:\n  table: [{', '.join(steps)}]\n" if steps else ""), encoding="utf-8")
    config = Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=str(yaml), dev_login=True, tokens=TOKENS)
    with TestClient(create_app(config)) as client:
        yield client


def test_me_plan_is_empty_without_a_policy(tmp_path):
    with core(tmp_path, {}) as client:
        assert client.get("/me/plan", headers=H1).json() == {}


def test_me_plan_needs_a_signed_in_user(tmp_path):
    with core(tmp_path, {}) as client:
        assert client.get("/me/plan").status_code == 401


def test_me_plan_passes_on_the_three_known_fields_and_nothing_else(tmp_path):
    app, seen = policy_stub({"trial_pages_left": 3, "pages_left": 40, "annual_until": "2027-01-01T00:00:00+00:00",
                             "internal_note": "x", "other_users": [1]})
    with serve_in_thread(app) as url, core(tmp_path, {"policy": url}) as client:
        assert client.get("/me/plan", headers=H1).json() == {"trial_pages_left": 3, "pages_left": 40,
                                                              "annual_until": "2027-01-01T00:00:00+00:00"}


def test_me_plan_passes_on_the_usage_figures_of_the_demo_policy(tmp_path):
    app, _ = policy_stub({"scans_used": 8, "scans_left": 2, "pages_used": 31, "max_pages_per_scan": 5, "internal_note": "x"})
    with serve_in_thread(app) as url, core(tmp_path, {"policy": url}) as client:
        assert client.get("/me/plan", headers=H1).json() == {"scans_used": 8, "scans_left": 2, "pages_used": 31, "max_pages_per_scan": 5}


def test_me_plan_drops_malformed_values(tmp_path):
    app, _ = policy_stub({"trial_pages_left": True, "pages_left": -4, "annual_until": 20270101,
                          "scans_used": "8", "scans_left": -1, "pages_used": 2.5, "max_pages_per_scan": False})
    with serve_in_thread(app) as url, core(tmp_path, {"policy": url}) as client:
        assert client.get("/me/plan", headers=H1).json() == {}


def test_me_plan_asks_only_about_the_caller_whatever_the_query_says(tmp_path):
    app, seen = policy_stub({"trial_pages_left": 1})
    with serve_in_thread(app) as url, core(tmp_path, {"policy": url}) as client:
        client.get("/me/plan", params={"user_id": "someone-else", "client_id": "another-tenant"}, headers=H1)
        client.get("/me/plan", headers=H2)
    assert seen["balance"] == [{"client_id": "demo", "user_id": "u1@local"}, {"client_id": "other", "user_id": "u2@local"}]


def test_me_plan_is_empty_when_the_policy_has_no_balance_or_is_broken(tmp_path):
    for status in (404, 500, 422):
        app, _ = policy_stub({"code": "not_found", "message": "no", "retryable": False}, status)
        with serve_in_thread(app) as url, core(tmp_path / str(status), {"policy": url}) as client:
            assert client.get("/me/plan", headers=H1).json() == {}
    with core(tmp_path / "down", {"policy": "http://127.0.0.1:9"}) as client:  # nothing listens
        assert client.get("/me/plan", headers=H1).json() == {}
    with serve_in_thread(create_stub("policy", broken="wrong_version")) as url, core(tmp_path / "refused", {"policy": url}) as client:
        assert client.get("/me/plan", headers=H1).json() == {}  # a refused contract version is never called


def test_me_plan_tolerates_an_answer_that_is_not_an_object(tmp_path):
    app, _ = policy_stub([1, 2, 3])
    with serve_in_thread(app) as url, core(tmp_path, {"policy": url}) as client:
        assert client.get("/me/plan", headers=H1).json() == {}


def test_a_failed_job_reports_zero_pages_and_a_finished_one_its_pages(tmp_path):
    app, seen = policy_stub()
    with serve_in_thread(app) as url, serve_in_thread(create_stub("ocr")) as ocr, serve_in_thread(create_stub("document")) as doc, \
            core(tmp_path, {"policy": url, "ocr": ocr, "document.table": doc}) as client:
        good = client.post("/jobs", headers=H1, files={"file": ("a.pdf", b"%PDF-1.4 x", "application/pdf")}).json()
        bad = client.post("/jobs", headers=H1, files={"file": ("b.pdf", b"junk first, %PDF later", "application/pdf")}).json()
        while run_once(client.app.state.store, client.app.state.registry, sleep=lambda s: None):
            pass
        statuses = {j["id"]: j["status"] for j in client.get("/jobs", headers=H1).json()}
    assert statuses == {good["id"]: "done", bad["id"]: "failed"}
    pages = {u["job_id"]: u["pages"] for u in seen["usage"]}
    assert pages == {good["id"]: 1, bad["id"]: 0}
    assert all(u["action"] == "scan" and u["caller"] == {"client_id": "demo", "user_id": "u1@local"} for u in seen["usage"])


def test_worker_start_fails_jobs_left_running_and_releases_their_hold(tmp_path):
    from datetime import datetime, timezone

    from core.worker import recover_running_jobs
    app, seen = policy_stub()
    now = datetime(2026, 12, 19, 2, 0, tzinfo=timezone.utc)
    with serve_in_thread(app) as url, core(tmp_path, {"policy": url}) as client:
        store, registry = client.app.state.store, client.app.state.registry
        stuck = store.create_job("demo", "u1@local", "SECRET-NAME.pdf", b"%PDF-1.4 x")
        queued = store.create_job("other", "u2@local", "q.pdf", b"%PDF-1.4 x")
        assert store.claim_next_job().id == stuck.id  # the worker died while this one ran
        assert [j.id for j in recover_running_jobs(store, registry, lambda: now)] == [stuck.id]
        job = store.get_job("demo", stuck.id)
        assert (job.status, job.error_code) == ("failed", "worker_restarted") and "again" in job.error_message
        assert store.get_job("other", queued.id).status == "queued"  # queued jobs wait for the worker as before
        assert recover_running_jobs(store, registry, lambda: now) == []
        with store._db() as db:
            audit = [dict(r) for r in db.execute("SELECT client_id, job_id, event, reason, at FROM audit")]
    assert [{k: u[k] for k in ("caller", "action", "pages", "job_id")} for u in seen["usage"]] == [
        {"caller": {"client_id": "demo", "user_id": "u1@local"}, "action": "scan", "pages": 0, "job_id": stuck.id}]
    assert audit == [{"client_id": "demo", "job_id": stuck.id, "event": "worker_restarted", "reason": None,
                      "at": now.isoformat()}]


def test_worker_start_finishes_a_job_whose_result_was_saved_and_reports_its_pages_once(tmp_path):
    from core.results import JobResult
    from core.worker import recover_running_jobs
    app, seen = policy_stub()
    with serve_in_thread(app) as url, core(tmp_path, {"policy": url}) as client:
        store, registry = client.app.state.store, client.app.state.registry
        saved = store.create_job("demo", "u1@local", "a.pdf", b"%PDF-1.4 x")
        lost = store.create_job("demo", "u1@local", "b.pdf", b"%PDF-1.4 x")
        assert store.claim_next_job().id == saved.id and store.claim_next_job().id == lost.id
        store.save_result("demo", saved.id, JobResult([], [], [], pages=3))  # the worker died before finish_job
        assert sorted(j.id for j in recover_running_jobs(store, registry)) == sorted([saved.id, lost.id])
        job = store.get_job("demo", saved.id)
        assert (job.status, job.error_code, job.error_message) == ("done", None, None)
        assert store.get_result("demo", saved.id) is not None
        assert store.get_job("demo", lost.id).status == "failed"
        assert recover_running_jobs(store, registry) == []
    assert {u["job_id"]: u["pages"] for u in seen["usage"]} == {saved.id: 3, lost.id: 0} and len(seen["usage"]) == 2


def test_finish_job_only_moves_a_running_job(tmp_path):
    with core(tmp_path, {}) as client:
        store = client.app.state.store
        job = store.create_job("demo", "u1@local", "a.pdf", b"%PDF-1.4 x")
        assert store.finish_job(job.id, "done") is False  # still queued
        store.claim_next_job()
        assert store.finish_job(job.id, "failed", "module_error", "x") is True
        assert store.finish_job(job.id, "done") is False  # failed stays failed
        assert store.get_job("demo", job.id).status == "failed"
