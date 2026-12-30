"""Core skeleton (Task B2): tenancy, round-robin queue, registry, policy hook, CORS, public config."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from contracts.stubs import create_stub, serve_in_thread
from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config
from core.registry import load_registry
from core.store import Store
from modules.policy_demo.service import LIFETIME_SCANS

ORIGIN = "http://localhost:3000"
TOKENS = {"token-a": ("tenant-a", "a@local"), "token-b": ("tenant-b", "b@local")}
A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}


def write_modules(tmp_path, modules: dict[str, str]) -> str:
    path = tmp_path / "modules.yaml"
    path.write_text("modules:\n" + "".join(f"  {k}: {v}\n" for k, v in modules.items()), encoding="utf-8")
    return str(path)


def make_client(tmp_path, modules: dict[str, str] | None = None) -> TestClient:
    config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"),
                    modules_file=write_modules(tmp_path, modules or {}), tokens=TOKENS, dev_login=True,
                    rate_limit_jobs_per_min=0)  # 0 = off: these loops test the demo policy, not the POST /jobs rate limit
    return TestClient(create_app(config))


def upload(client, headers, name="statement.pdf"):
    return client.post("/jobs", headers=headers, files={"file": (name, b"%PDF-1.4 test", "application/pdf")})


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path) as c:
        yield c


# ---- tenancy -----------------------------------------------------------------------------------------------------

def test_job_of_other_tenant_is_404(client):
    job = upload(client, A).json()
    assert client.get(f"/jobs/{job['id']}", headers=A).status_code == 200
    r = client.get(f"/jobs/{job['id']}", headers=B)
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"
    assert client.get(f"/jobs/{job['id']}/file", headers=B).status_code == 404


def test_list_never_returns_other_tenant_jobs(client):
    a_ids = {upload(client, A).json()["id"] for _ in range(2)}
    b_ids = {upload(client, B).json()["id"]}
    assert {j["id"] for j in client.get("/jobs", headers=A).json()} == a_ids
    assert {j["id"] for j in client.get("/jobs", headers=B).json()} == b_ids


def test_delete_other_tenant_job_is_404(client):
    job = upload(client, A).json()
    assert client.delete(f"/jobs/{job['id']}", headers=B).status_code == 404
    assert client.get(f"/jobs/{job['id']}", headers=A).status_code == 200  # still there for its owner
    assert client.delete(f"/jobs/{job['id']}", headers=A).status_code == 204
    assert client.get(f"/jobs/{job['id']}", headers=A).status_code == 404


def test_queue_serves_tenants_round_robin(tmp_path):
    store = Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)
    a_jobs = [store.create_job("tenant-a", "a@local", f"a{i}.pdf", b"%PDF") for i in range(3)]
    b_job = store.create_job("tenant-b", "b@local", "b.pdf", b"%PDF")
    order = [store.claim_next_job() for _ in range(4)]
    assert [j.id for j in order] == [a_jobs[0].id, b_job.id, a_jobs[1].id, a_jobs[2].id]
    assert all(j.status == "running" for j in order)
    assert store.claim_next_job() is None


# ---- registry ----------------------------------------------------------------------------------------------------

def test_unsupported_contract_version_is_refused_and_reported(tmp_path):
    with serve_in_thread(create_stub("ocr", broken="wrong_version")) as bad, serve_in_thread(create_stub("export")) as good:
        registry = load_registry(write_modules(tmp_path, {"ocr": bad, "export": good}))
        statuses = registry.check()
        assert statuses["ocr"].status == "refused"
        assert "ca-extract/9" in statuses["ocr"].error
        assert statuses["export"].status == "ok"
        with pytest.raises(LookupError):
            registry.url("ocr")
        assert registry.url("export") == good
        assert registry.url("document") is None  # not configured

        with make_client(tmp_path, {"ocr": bad, "export": good}) as c:
            body = c.get("/status").json()
            assert body["modules"]["ocr"]["status"] == "refused"
            assert "ca-extract/9" in body["modules"]["ocr"]["error"]
            assert body["modules"]["export"]["status"] == "ok"


# ---- policy ------------------------------------------------------------------------------------------------------

def test_policy_unconfigured_allows(client):
    r = upload(client, A)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "queued"


def deny_policy() -> FastAPI:
    app = create_stub("policy")
    app.router.routes = [r for r in app.router.routes if getattr(r, "path", None) != "/authorize"]

    @app.post("/authorize")
    def authorize():
        return {"allow": False, "reason": "trial_exhausted", "limits": {}}

    return app


def test_policy_deny_returns_reason(tmp_path):
    with serve_in_thread(deny_policy()) as policy, make_client(tmp_path, {"policy": policy}) as c:
        r = upload(c, A)
        assert r.status_code == 402
        assert r.json() == {"code": "trial_exhausted", "message": r.json()["message"], "retryable": False}
        assert c.get("/jobs", headers=A).json() == []  # no job created


def _zip_without_word_document() -> bytes:
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("readme.txt", "an archive, not a Word file")
    return buf.getvalue()


@pytest.mark.parametrize("name, data", [("archive.zip", _zip_without_word_document()), ("a.gif", b"GIF89a..."),
                                        ("notes.txt", b"just some text")])
def test_unsupported_type_is_415_before_the_policy_counts_a_scan(tmp_path, name, data):
    from modules.policy_demo.app import create_app as create_policy
    with serve_in_thread(create_policy(str(tmp_path / "policy.db"))) as policy, make_client(tmp_path, {"policy": policy}) as c:
        r = c.post("/jobs", headers=A, files={"file": (name, data, "application/octet-stream")})
        assert r.status_code == 415, r.text
        assert r.json()["code"] == "unsupported_type" and "PDF" in r.json()["message"]
        assert c.get("/jobs", headers=A).json() == []
        assert [upload(c, A).status_code for _ in range(LIFETIME_SCANS)] == [200] * LIFETIME_SCANS  # every demo scan is still there
        png = c.post("/jobs", headers=A, files={"file": ("s.png", b"\x89PNG\r\n\x1a\n...", "image/png")})
        assert png.status_code == 402  # a supported type does reach the policy


# ---- http surface ------------------------------------------------------------------------------------------------

def test_cors_rejects_other_origin(client):
    ok = client.get("/public-config", headers={"Origin": ORIGIN})
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == ORIGIN
    bad = client.get("/public-config", headers={"Origin": "https://evil.example"})
    assert bad.status_code == 403
    assert bad.json()["code"] == "forbidden_origin"
    assert "access-control-allow-origin" not in bad.headers
    pre = client.options("/jobs", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in pre.headers


def test_public_config_shape(client):
    r = client.get("/public-config")  # public: no token
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body["brand"]["name"], str)
    assert isinstance(body["googleClientId"], str)
    assert body["devLogin"] is True  # this fixture turns dev login on; it is off by default (tests/test_identity.py)
    assert isinstance(body["documentTypes"], list)
    assert isinstance(body["limits"]["maxPages"], int) and isinstance(body["limits"]["maxFileMb"], int)
    assert isinstance(body["screens"], list)


def test_public_config_passes_the_optional_trial_through(tmp_path):
    config = Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=write_modules(tmp_path, {}))
    assert "trial" not in TestClient(create_app(config)).get("/public-config").json()  # no trial claim unless configured
    config.public_config["trial"] = {"scans": 2, "pages": 3}
    assert TestClient(create_app(config)).get("/public-config").json()["trial"] == {"scans": 2, "pages": 3}


def test_missing_or_bad_token_is_401(client):
    for headers in ({}, {"Authorization": "Bearer nope"}):
        r = client.get("/jobs", headers=headers)
        assert r.status_code == 401
        assert r.json()["code"] == "unauthorized"
