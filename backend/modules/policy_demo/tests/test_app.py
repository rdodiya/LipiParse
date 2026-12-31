"""policy_demo over HTTP: its routes, the core in front of it (402 trial_exhausted, removed policy allows, per-IP limit,
X-Forwarded-For, page limit in the worker, usage after a job), and the contract suite (`--kind policy`) against the real app."""
import contextlib
import subprocess
import sys
from pathlib import Path

from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from contracts.stubs import create_stub, serve_in_thread
from tests.keys import FILE_KEY
from core.app import create_app as create_core
from core.config import Config
from core.worker import run_once
from modules.policy_demo.app import create_app
from modules.policy_demo.service import DemoPolicy

BACKEND = Path(__file__).resolve().parents[3]
TOKENS = {f"t-{u}": ("demo", f"{u}@local") for u in (f"u{i}" for i in range(1, 13))}


def h(user, forwarded=None):
    headers = {"Authorization": f"Bearer t-{user}"}
    if forwarded:
        headers["X-Forwarded-For"] = forwarded
    return headers


def upload(client, headers):
    return client.post("/jobs", headers=headers, files={"file": ("s.pdf", b"%PDF-1.4 test", "application/pdf")})


@contextlib.contextmanager
def core(tmp_path, modules: dict[str, str], **overrides):
    yaml = tmp_path / "modules.yaml"
    lines = "".join(f"  {k}: {v}\n" for k, v in modules.items())
    steps = [k for k in ("ocr", "document.table") if k in modules]
    yaml.write_text(f"modules:\n{lines}" + (f"pipelines:\n  table: [{', '.join(steps)}]\n" if steps else ""), encoding="utf-8")
    config = Config(file_key=FILE_KEY, cors_origin="http://localhost:3000", data_dir=str(tmp_path / "data"), modules_file=str(yaml),
                    dev_login=True, tokens=TOKENS, **{"rate_limit_jobs_per_min": 0, **overrides})  # these tests count scans, not minutes
    with TestClient(create_core(config)) as client:
        yield client


@contextlib.contextmanager
def demo_policy(tmp_path):
    db = str(tmp_path / "policy_demo.db")
    with serve_in_thread(create_app(db)) as url:
        yield url, db


# ---- the module's own routes ---------------------------------------------------------------------------------------

def test_manifest(tmp_path):
    body = TestClient(create_app(str(tmp_path / "p.db"))).get("/manifest").json()
    assert body["name"] == "policy_demo" and body["kind"] == "policy" and "scan" in body["capabilities"]


def test_authorize_and_usage_over_http(tmp_path):
    client = TestClient(create_app(str(tmp_path / "p.db")))
    caller = {"client_id": "demo", "user_id": "u1", "ip": "203.0.113.7"}
    for _ in range(10):
        assert client.post("/authorize", json={"caller": caller, "action": "scan"}).json()["allow"] is True
    denied = client.post("/authorize", json={"caller": caller, "action": "scan"}).json()
    assert denied["allow"] is False and denied["reason"] == "trial_exhausted"
    assert client.post("/usage", json={"caller": caller, "action": "scan", "pages": 2, "job_id": "j1"}).json() == {"ok": True}


def test_bad_requests_use_the_error_shape(tmp_path):
    client = TestClient(create_app(str(tmp_path / "p.db")))
    for body in ({"action": "scan"}, {"caller": {"client_id": "", "user_id": "u"}, "action": "scan"},
                 {"caller": {"client_id": "c", "user_id": "u"}, "action": "scan", "pages": -1}):
        r = client.post("/authorize", json=body)
        assert r.status_code == 422 and set(r.json()) == {"code", "message", "retryable"}


# ---- through the core ----------------------------------------------------------------------------------------------

def test_eleventh_demo_scan_refused_with_trial_exhausted(tmp_path):
    with demo_policy(tmp_path) as (url, _), core(tmp_path, {"policy": url}) as client:
        for _ in range(10):
            assert upload(client, h("u1")).status_code == 200
        eleventh = upload(client, h("u1"))
        assert eleventh.status_code == 402
        assert eleventh.json()["code"] == "trial_exhausted" and eleventh.json()["retryable"] is False
        assert len(client.get("/jobs", headers=h("u1")).json()) == 10  # the refused upload stored nothing


def test_policy_removed_allows_scan(tmp_path):
    with demo_policy(tmp_path) as (url, _):
        with core(tmp_path, {"policy": url}) as client:
            for _ in range(10):
                upload(client, h("u1"))
            assert upload(client, h("u1")).status_code == 402
        with core(tmp_path, {}) as client:  # same data, `policy` taken out of modules.yaml
            assert upload(client, h("u1")).status_code == 200


def test_per_ip_daily_limit_through_the_core(tmp_path):
    with demo_policy(tmp_path) as (url, _), core(tmp_path, {"policy": url}) as client:
        for user in (f"u{i}" for i in range(1, 11)):
            assert upload(client, h(user)).status_code == 200
        assert upload(client, h("u11")).json()["code"] == "trial_exhausted"


def test_x_forwarded_for_ignored_unless_trusted(tmp_path):
    with demo_policy(tmp_path) as (url, _), core(tmp_path, {"policy": url}) as client:
        for user in (f"u{i}" for i in range(1, 11)):
            upload(client, h(user, forwarded="203.0.113.1"))
        # A spoofed header from an untrusted peer does not buy a fresh IP allowance.
        assert upload(client, h("u11", forwarded="203.0.113.99")).status_code == 402


def test_x_forwarded_for_used_from_a_trusted_proxy(tmp_path):
    # TestClient's peer address is "testclient"; trusting it stands in for Caddy on 127.0.0.1.
    with demo_policy(tmp_path) as (url, _), core(tmp_path, {"policy": url}, trusted_proxies=frozenset({"testclient"})) as client:
        for user in (f"u{i}" for i in range(1, 11)):
            assert upload(client, h(user, forwarded="203.0.113.1")).status_code == 200
        assert upload(client, h("u11", forwarded="203.0.113.1")).status_code == 402
        assert upload(client, h("u11", forwarded="203.0.113.2")).status_code == 200


def six_page_ocr():
    app = create_stub("ocr")
    pages = [{"page": i, "width": 100, "height": 100, "blocks": [{"text": "Hello", "bbox": [0, 0, 10, 10]}]} for i in range(1, 7)]

    @app.middleware("http")
    async def four_pages(request, call_next):
        return JSONResponse({"pages": pages}) if request.url.path == "/extract" else await call_next(request)
    return app


def test_page_limit_5_fails_the_job_in_the_worker(tmp_path):
    with demo_policy(tmp_path) as (url, _), serve_in_thread(six_page_ocr()) as ocr, \
            serve_in_thread(create_stub("document")) as doc, \
            core(tmp_path, {"policy": url, "ocr": ocr, "document.table": doc}) as client:
        job = upload(client, h("u1")).json()
        run_once(client.app.state.store, client.app.state.registry, sleep=lambda s: None)
        body = client.get(f"/jobs/{job['id']}", headers=h("u1")).json()
        assert body["status"] == "failed" and body["error"]["code"] == "page_limit"


def test_usage_recorded_after_a_finished_job(tmp_path):
    with demo_policy(tmp_path) as (url, db), serve_in_thread(create_stub("ocr")) as ocr, \
            serve_in_thread(create_stub("document")) as doc, \
            core(tmp_path, {"policy": url, "ocr": ocr, "document.table": doc}) as client:
        job = upload(client, h("u1")).json()
        run_once(client.app.state.store, client.app.state.registry, sleep=lambda s: None)
        assert client.get(f"/jobs/{job['id']}", headers=h("u1")).json()["status"] == "done"
        assert DemoPolicy(db).pages_used({"client_id": "demo", "user_id": "u1@local"}) == 1  # the ocr stub's one page


def test_balance_reports_scans_and_pages_used_and_left(tmp_path):
    """Replaces the old "demo has no balance (404)" test: GET /balance now reports the demo's scans and pages."""
    client = TestClient(create_app(str(tmp_path / "p.db")))
    me, other = {"client_id": "c", "user_id": "u"}, {"client_id": "c", "user_id": "v"}
    assert client.get("/balance", params=me).json() == {"scans_used": 0, "scans_left": 10, "pages_used": 0, "max_pages_per_scan": 5}
    for n in range(3):
        assert client.post("/authorize", json={"caller": me, "action": "scan"}).json()["allow"]
    client.post("/usage", json={"caller": me, "action": "scan", "pages": 4, "job_id": "j1"})
    client.post("/usage", json={"caller": other, "action": "scan", "pages": 5, "job_id": "j2"})
    assert client.get("/balance", params=me).json() == {"scans_used": 3, "scans_left": 7, "pages_used": 4, "max_pages_per_scan": 5}
    assert client.get("/balance", params={"client_id": "c"}).status_code == 422  # both ids are required
    with demo_policy(tmp_path) as (url, _), core(tmp_path, {"policy": url}) as client:  # the core passes it on for GET /me/plan
        assert client.get("/me/plan", headers=h("u1")).json() == {"scans_used": 0, "scans_left": 10, "pages_used": 0, "max_pages_per_scan": 5}
        assert upload(client, h("u1")).status_code == 200
        assert client.get("/me/plan", headers=h("u1")).json()["scans_used"] == 1
        assert client.get("/me/plan", headers=h("u2")).json()["scans_used"] == 0


def test_contract_suite_passes_against_the_real_module(tmp_path):
    with serve_in_thread(create_app(str(tmp_path / "contract.db"))) as url:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "contracts/tests", "--base-url", url, "--kind", "policy", "-q", "-p", "no:cacheprovider"],
            cwd=BACKEND, capture_output=True, text=True, timeout=180,
        )
    assert result.returncode == 0, result.stdout[-2000:]
