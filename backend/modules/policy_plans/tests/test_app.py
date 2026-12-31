"""policy_plans over HTTP: its routes, the operator's /grant, startup checks, and the core in front of it (402 through
POST /jobs, packs and the annual plan granted over HTTP, the worker's usage report, /me/plan, /public-config prices).
All numbers are made up for the tests; the real prices are never in code."""
import contextlib
import json
import logging
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from contracts.stubs import create_stub, serve_in_thread
from tests.keys import FILE_KEY
from core.app import create_app as create_core
from core.config import Config, load_config as load_core_config
from core.worker import run_once
from modules.policy_plans import app as plans_app
from modules.policy_plans.app import create_app
from modules.policy_plans.service import ConfigError, PlansConfig, load_config as load_plans_config, public_plans
from tests.pdfs import make_pdf

BACKEND = Path(__file__).resolve().parents[3]
TOKEN = "operator-token-0123456789"
NOW = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
CONFIG = {"trial_pages": 5, "currency": "INR", "packs": [{"id": "small", "pages": 20, "price": 111}], "annual": {"price": 333, "days": 30}}
CALLER = {"client_id": "demo", "user_id": "u1@local"}
TOKENS = {f"t-{u}": ("demo", f"{u}@local") for u in ("u1", "u2")}


@pytest.fixture(autouse=True)
def operator_token(monkeypatch):
    monkeypatch.setenv("POLICY_PLANS_ADMIN_TOKEN", TOKEN)
    monkeypatch.delenv("POLICY_PLANS_PUBLIC_CONFIG", raising=False)


def build(tmp_path, clock=None, **changes):
    return create_app(str(tmp_path / "plans.db"), config=PlansConfig(**{**CONFIG, **changes}), clock=clock)


def grant(client, body, token=TOKEN):
    return client.post("/grant", json=body, headers={"X-Admin-Token": token} if token is not None else {})


# ---- the module's own routes ----------------------------------------------------------------------------------------

def test_manifest(tmp_path):
    body = TestClient(build(tmp_path)).get("/manifest").json()
    assert body["name"] == "policy_plans" and body["kind"] == "policy" and "scan" in body["capabilities"]


def test_authorize_usage_and_balance_over_http(tmp_path):
    client = TestClient(build(tmp_path))
    assert client.post("/authorize", json={"caller": CALLER, "action": "scan", "pages": 3}).json() == {
        "allow": True, "reason": None, "limits": {"max_pages": 3}}
    denied = client.post("/authorize", json={"caller": CALLER, "action": "scan", "pages": 3}).json()
    assert denied["allow"] is False and denied["reason"] == "trial_exhausted"
    assert client.post("/usage", json={"caller": CALLER, "action": "scan", "pages": 3, "job_id": "j1"}).json() == {"ok": True}
    assert client.get("/balance", params=CALLER).json() == {"trial_pages_left": 2}


def test_bad_requests_use_the_error_shape(tmp_path):
    client = TestClient(build(tmp_path))
    for body in ({"action": "scan"}, {"caller": {"client_id": "", "user_id": "u"}, "action": "scan"},
                 {"caller": CALLER, "action": "scan", "pages": -1}, {"caller": CALLER, "action": "scan", "pages": 10 ** 30}):
        r = client.post("/authorize", json=body)
        assert r.status_code == 422 and set(r.json()) == {"code", "message", "retryable"}
    r = client.get("/balance", params={"client_id": "demo"})
    assert r.status_code == 422 and set(r.json()) == {"code", "message", "retryable"}


# ---- the operator's grant -------------------------------------------------------------------------------------------

PACK = {"client_id": "demo", "user_id": "u1@local", "kind": "pack", "pack_id": "small"}


def test_grant_needs_the_admin_token(tmp_path):
    client = TestClient(build(tmp_path))
    assert grant(client, PACK, token=None).status_code == 401
    assert grant(client, PACK, token="wrong-token-0123456789").status_code == 403
    assert grant(client, PACK, token=TOKEN[:-1]).status_code == 403
    assert client.get("/balance", params=CALLER).json() == {"trial_pages_left": 5}  # nothing was granted
    assert grant(client, {"nonsense": 1}, token=None).status_code == 401  # the token is checked before the body


def test_grant_compares_the_token_in_constant_time(tmp_path, monkeypatch):
    seen = []
    real = plans_app.hmac.compare_digest
    monkeypatch.setattr(plans_app.hmac, "compare_digest", lambda a, b: seen.append((a, b)) or real(a, b))
    grant(TestClient(build(tmp_path)), PACK, token="wrong-token-0123456789")
    assert seen and all(isinstance(a, bytes) and isinstance(b, bytes) for a, b in seen)


def test_a_non_ascii_token_is_just_wrong(tmp_path):
    assert grant(TestClient(build(tmp_path)), PACK, token="tök€n".encode("utf-8")).status_code == 403


def test_without_an_admin_token_in_the_environment_there_is_no_grant_route(tmp_path, monkeypatch):
    monkeypatch.delenv("POLICY_PLANS_ADMIN_TOKEN")
    client = TestClient(build(tmp_path))
    assert grant(client, PACK, token=TOKEN).status_code == 404
    assert client.post("/authorize", json={"caller": CALLER, "action": "scan"}).status_code == 200  # the policy itself still runs


def test_a_short_admin_token_refuses_to_start(tmp_path, monkeypatch):
    monkeypatch.setenv("POLICY_PLANS_ADMIN_TOKEN", "short")
    with pytest.raises(ConfigError, match="POLICY_PLANS_ADMIN_TOKEN"):
        build(tmp_path)


def test_grant_pack_then_replay_credits_once(tmp_path):
    client = TestClient(build(tmp_path))
    first = grant(client, {**PACK, "grant_id": "order-1"})
    again = grant(client, {**PACK, "grant_id": "order-1"})
    assert first.status_code == again.status_code == 200
    assert first.json() == {"ok": True, "replayed": False, "grant_id": "order-1", "trial_pages_left": 5, "pages_left": 20}
    assert again.json()["replayed"] is True and again.json()["pages_left"] == 20


def test_grant_errors_use_the_error_shape(tmp_path):
    client = TestClient(build(tmp_path))
    cases = [({**PACK, "pack_id": "nope"}, 422, "unknown_plan"), ({**PACK, "pack_id": None}, 422, "unknown_plan"),
             ({**PACK, "kind": "lifetime"}, 422, "invalid_request"), ({"kind": "pack"}, 422, "invalid_request")]
    for body, status, code in cases:
        r = grant(client, body)
        assert (r.status_code, r.json()["code"]) == (status, code) and set(r.json()) == {"code", "message", "retryable"}
    grant(client, {**PACK, "grant_id": "g1"})
    other = grant(client, {**PACK, "user_id": "u2@local", "grant_id": "g1"})
    assert other.status_code == 409 and other.json()["code"] == "grant_conflict"
    no_annual = TestClient(build(tmp_path / "x", annual=None))
    assert grant(no_annual, {**PACK, "kind": "annual", "pack_id": None}).status_code == 422


def test_annual_expiry_uses_the_injected_clock(tmp_path):
    now = [NOW]
    client = TestClient(build(tmp_path, clock=lambda: now[0]))
    assert grant(client, {**PACK, "kind": "annual", "pack_id": None}).json()["annual_until"] == (NOW + timedelta(days=30)).isoformat()
    big = {"caller": CALLER, "action": "scan", "pages": 900}
    assert client.post("/authorize", json=big).json()["allow"] is True
    now[0] = NOW + timedelta(days=30)
    assert client.post("/authorize", json=big).json()["reason"] == "trial_exhausted"


def test_secrets_never_reach_the_logs(tmp_path, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    client = TestClient(build(tmp_path))
    grant(client, PACK)
    grant(client, PACK, token="wrong-token-0123456789")
    grant(client, {"kind": "pack"}, token="wrong-token-0123456789")
    client.post("/authorize", json={"caller": CALLER, "action": "scan", "pages": 1})
    out = capfd.readouterr()
    for text in (caplog.text, out.out, out.err):
        assert TOKEN not in text and "wrong-token" not in text


# ---- startup checks -------------------------------------------------------------------------------------------------

def test_the_config_path_is_required_and_bad_configs_refuse_to_start(tmp_path, monkeypatch):
    monkeypatch.delenv("POLICY_PLANS_CONFIG", raising=False)
    with pytest.raises(ConfigError, match="POLICY_PLANS_CONFIG"):
        create_app(str(tmp_path / "p.db"))
    for name, data in {"neg": {**CONFIG, "trial_pages": -1}, "dup": {**CONFIG, "packs": CONFIG["packs"] * 2},
                       "price": {**CONFIG, "annual": {"price": "free", "days": 5}}}.items():
        path = tmp_path / f"{name}.yaml"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        monkeypatch.setenv("POLICY_PLANS_CONFIG", str(path))
        with pytest.raises(ConfigError):
            create_app(str(tmp_path / "p.db"))


def test_the_module_reads_its_config_from_the_environment(tmp_path, monkeypatch):
    path = tmp_path / "plans.yaml"
    path.write_text(yaml.safe_dump(CONFIG), encoding="utf-8")
    monkeypatch.setenv("POLICY_PLANS_CONFIG", str(path))
    monkeypatch.setenv("POLICY_PLANS_DB", str(tmp_path / "env.db"))
    client = TestClient(create_app())
    assert client.get("/balance", params=CALLER).json() == {"trial_pages_left": 5} and (tmp_path / "env.db").is_file()


def test_the_module_refuses_to_start_when_public_config_disagrees(tmp_path, monkeypatch):
    public = tmp_path / "public-config.json"
    public.write_text(json.dumps({"plans": public_plans(PlansConfig(**CONFIG))}), encoding="utf-8")
    monkeypatch.setenv("POLICY_PLANS_PUBLIC_CONFIG", str(public))
    build(tmp_path)  # agrees
    with pytest.raises(ConfigError, match="plans"):
        build(tmp_path, packs=[{"id": "small", "pages": 20, "price": 112}])


def test_the_contract_suite_passes_against_the_real_module(tmp_path):
    with serve_in_thread(build(tmp_path)) as url:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "contracts/tests", "--base-url", url, "--kind", "policy", "-q", "-p", "no:cacheprovider"],
            cwd=BACKEND, capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stdout[-2000:]


# ---- through the core -----------------------------------------------------------------------------------------------

def h(user):
    return {"Authorization": f"Bearer t-{user}"}


def upload(client, user="u1", pages=3):
    return client.post("/jobs", headers=h(user), files={"file": ("s.pdf", make_pdf(pages), "application/pdf")})


@contextlib.contextmanager
def core(tmp_path, modules: dict[str, str], **overrides):
    yaml_file = tmp_path / "modules.yaml"
    lines = "".join(f"  {k}: {v}\n" for k, v in modules.items())
    steps = [k for k in ("ocr", "document.table") if k in modules]
    yaml_file.write_text(f"modules:\n{lines}" + (f"pipelines:\n  table: [{', '.join(steps)}]\n" if steps else ""), encoding="utf-8")
    config = Config(file_key=FILE_KEY, cors_origin="http://localhost:3000", data_dir=str(tmp_path / "data"), modules_file=str(yaml_file),
                    dev_login=True, tokens=TOKENS, **overrides)
    with TestClient(create_core(config)) as client:
        yield client


@contextlib.contextmanager
def plans_module(tmp_path, **changes):
    with serve_in_thread(build(tmp_path, **changes)) as url:
        yield url


def operator_grant(url, user="u1@local", **body):
    r = httpx.post(f"{url}/grant", json={"client_id": "demo", "user_id": user, **body}, headers={"X-Admin-Token": TOKEN})
    assert r.status_code == 200, r.text
    return r.json()


def run_worker(client):
    while run_once(client.app.state.store, client.app.state.registry, sleep=lambda s: None):
        pass


def test_trial_page_cap_refuses_with_trial_exhausted(tmp_path):
    with plans_module(tmp_path) as url, core(tmp_path, {"policy": url}) as client:
        assert upload(client, pages=3).status_code == 200
        refused = upload(client, pages=3)  # 3 + 3 > 5 trial pages
        assert refused.status_code == 402
        # updated: the message used to be the generic "This scan is not allowed."; it now says what is left
        assert refused.json() == {"code": "trial_exhausted", "message": "This file has 3 pages but you have 2 pages left.", "retryable": False}
        assert len(client.get("/jobs", headers=h("u1")).json()) == 1  # the refused upload stored nothing
        assert upload(client, pages=2).status_code == 200  # the pages that are left still work
        none_left = upload(client, pages=1)
        assert none_left.status_code == 402 and none_left.json()["message"] == "This file has 1 page but you have 0 pages left."
        assert upload(client, user="u2", pages=5).status_code == 200  # another user has their own trial


def test_pack_raises_cap(tmp_path):
    with plans_module(tmp_path) as url, core(tmp_path, {"policy": url}) as client:
        assert upload(client, pages=5).status_code == 200
        assert upload(client, pages=1).status_code == 402
        operator_grant(url, kind="pack", pack_id="small")
        assert upload(client, pages=20).status_code == 200
        assert upload(client, pages=1).status_code == 402
        assert upload(client, user="u2", pages=6).status_code == 402  # the pack was bought by u1 only


def test_annual_plan_removes_cap(tmp_path):
    now = [NOW]
    with serve_in_thread(build(tmp_path, clock=lambda: now[0])) as url, core(tmp_path, {"policy": url}) as client:
        assert upload(client, pages=5).status_code == 200
        assert upload(client, pages=40).status_code == 402
        operator_grant(url, kind="annual")
        job = upload(client, pages=40)
        assert job.status_code == 200
        assert client.get("/me/plan", headers=h("u1")).json()["annual_until"] == (NOW + timedelta(days=30)).isoformat()
        now[0] = NOW + timedelta(days=31)
        assert upload(client, pages=40).status_code == 402  # expired: the cap is back


def test_prices_come_from_config(tmp_path, monkeypatch):
    """One plans config -> the block the core serves (made with the module's own generator) -> /public-config. Change the
    config and the output follows; with nothing for sale there is no `plans` at all."""
    def serve(prices: dict) -> dict:
        cfg_file, public = tmp_path / "plans.yaml", tmp_path / "public-config.json"
        cfg_file.write_text(yaml.safe_dump({"trial_pages": 5, "currency": "INR", **prices}), encoding="utf-8")
        block = public_plans(load_plans_config(str(cfg_file)))
        public.write_text(json.dumps({"brand": {"name": "T"}, **({"plans": block} if block else {})}), encoding="utf-8")
        monkeypatch.setenv("PUBLIC_CONFIG_FILE", str(public))
        config = load_core_config(str(tmp_path / "no-core.env"))
        config.modules_file, config.data_dir, config.file_key = str(tmp_path / "none.yaml"), str(tmp_path / "data"), FILE_KEY
        with TestClient(create_core(config)) as client:
            return client.get("/public-config").json()

    first = serve({"packs": [{"id": "a", "pages": 7, "price": 7771}], "annual": {"price": 8882, "days": 10}})
    assert first["plans"] == {"currency": "INR", "packs": [{"id": "a", "pages": 7, "price": 7771}], "annual": {"price": 8882}}
    second = serve({"packs": [{"id": "a", "pages": 7, "price": 6173}, {"id": "b", "pages": 9, "price": 5819}]})
    assert second["plans"] == {"currency": "INR", "packs": [{"id": "a", "pages": 7, "price": 6173}, {"id": "b", "pages": 9, "price": 5819}]}
    assert "plans" not in serve({})  # nothing for sale: no `plans`, the frontend says "not available yet"
    source = "".join(p.read_text(encoding="utf-8") for d in ("core", "modules/policy_plans") for p in (BACKEND / d).glob("*.py"))
    assert not any(str(n) in source for n in (7771, 8882, 6173, 5819))  # no price is written in code


def test_a_finished_job_spends_the_pages_it_read_not_the_pages_held(tmp_path):
    with plans_module(tmp_path) as url, serve_in_thread(create_stub("ocr")) as ocr, serve_in_thread(create_stub("document")) as doc, \
            core(tmp_path, {"policy": url, "ocr": ocr, "document.table": doc}) as client:
        assert upload(client, pages=3).status_code == 200
        assert client.get("/me/plan", headers=h("u1")).json() == {"trial_pages_left": 2}  # 3 held
        run_worker(client)  # the ocr stub reads 1 page
        assert client.get("/me/plan", headers=h("u1")).json() == {"trial_pages_left": 4}
        image = client.post("/jobs", headers=h("u1"), files={"file": ("s.png", b"\x89PNG\r\n\x1a\n data", "image/png")})
        assert image.status_code == 200  # page count unknown: 1 page held
        assert client.get("/me/plan", headers=h("u1")).json() == {"trial_pages_left": 3}
        run_worker(client)  # the stub reads 1 page from it
        assert client.get("/me/plan", headers=h("u1")).json() == {"trial_pages_left": 3}


def test_a_failed_job_costs_no_pages(tmp_path):
    with plans_module(tmp_path) as url, core(tmp_path, {"policy": url}) as client:  # no pipeline: every job fails
        assert upload(client, pages=4).status_code == 200
        assert upload(client, pages=4).status_code == 402  # held while queued
        run_worker(client)
        job = client.get("/jobs", headers=h("u1")).json()[0]
        assert job["status"] == "failed"
        assert client.get("/me/plan", headers=h("u1")).json() == {"trial_pages_left": 5}
        assert upload(client, pages=4).status_code == 200


def test_me_plan_reports_only_the_callers_balance(tmp_path):
    with plans_module(tmp_path) as url, core(tmp_path, {"policy": url}) as client:
        operator_grant(url, user="u2@local", kind="pack", pack_id="small")
        upload(client, user="u1", pages=2)
        assert client.get("/me/plan", headers=h("u1")).json() == {"trial_pages_left": 3}
        assert client.get("/me/plan", headers=h("u2")).json() == {"trial_pages_left": 5, "pages_left": 20}
        # asking for someone else is not possible: the ids come from the token, a query string is ignored
        assert client.get("/me/plan", params={"user_id": "u2@local", "client_id": "demo"}, headers=h("u1")).json() == {"trial_pages_left": 3}
        assert client.get("/me/plan").status_code == 401
