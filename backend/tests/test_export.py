"""GET /jobs/{id}/export (Task B6): the latest revision rendered by the export module over HTTP, tenant-scoped,
policy limits passed on as render options."""
import contextlib
import csv
import io
from urllib.parse import unquote

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image

from contracts.stubs import create_stub, serve_in_thread
from tests.jobstate import finish
from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config
from core.results import JobResult
from modules.export_xlsx.app import create_app as create_export

ORIGIN = "http://localhost:3000"
TOKENS = {"token-a": ("tenant-a", "a@local"), "token-b": ("tenant-b", "b@local")}
A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}
COLUMNS = [{"field": "date", "header": "Date"}, {"field": "amount", "header": "Amount"}]
ROWS = [{"date": f"0{d}/04/2026", "amount": f"{d},13,530.00"} for d in range(1, 9)]


def policy_app(limits: dict, allow: bool = True, reason: str | None = None) -> FastAPI:
    app = create_stub("policy")
    app.router.routes = [r for r in app.router.routes if getattr(r, "path", None) != "/authorize"]
    seen = app.state.seen = []

    @app.post("/authorize")
    async def authorize(request: Request):
        seen.append(await request.json())
        return {"allow": allow, "reason": reason, "limits": limits}

    return app


@contextlib.contextmanager
def system(tmp_path, policy=None, export_url: str | None = None):
    """The real export module (or the given URL), an optional policy stub, a core app; yields (client, store)."""
    with contextlib.ExitStack() as stack:
        export = export_url or stack.enter_context(serve_in_thread(create_export()))
        modules = f"  export: {export}\n"
        if policy is not None:
            modules += f"  policy: {stack.enter_context(serve_in_thread(policy))}\n"
        (tmp_path / "modules.yaml").write_text(f"modules:\n{modules}", encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "modules.yaml"), tokens=TOKENS, dev_login=True)
        with TestClient(create_app(config)) as client:
            yield client, client.app.state.store


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "red").save(buf, "PNG")
    return buf.getvalue()


def done_job(store, name="statement.pdf", tenant="tenant-a", rows=ROWS, details=(), images=None):
    job = store.create_job(tenant, "u@local", name, b"%PDF-1.4 test")
    store.save_result(tenant, job.id, JobResult(COLUMNS, rows, [], details=list(details), images=images))
    finish(store, job.id, "done")
    return job


def csv_rows(response) -> list[list[str]]:
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"), newline="")))


def test_export_endpoint_other_tenant_404(tmp_path):
    with system(tmp_path) as (client, store):
        job = done_job(store)
        assert client.get(f"/jobs/{job.id}/export?format=csv", headers=A).status_code == 200
        r = client.get(f"/jobs/{job.id}/export?format=csv", headers=B)
        assert r.status_code == 404 and r.json()["code"] == "not_found"
        assert client.get(f"/jobs/{job.id}/export?format=csv").status_code == 401


def test_export_renders_all_three_formats_with_download_headers(tmp_path):
    with system(tmp_path) as (client, store):
        job = done_job(store, "Statement 2026.pdf")
        x = client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A)
        assert x.status_code == 200 and "spreadsheetml.sheet" in x.headers["content-type"]
        assert x.headers["content-disposition"] == "attachment; filename*=UTF-8''Statement%202026.xlsx"
        assert load_workbook(io.BytesIO(x.content)).active["B2"].value == "1,13,530.00"  # text, as given
        assert csv_rows(client.get(f"/jobs/{job.id}/export?format=csv", headers=A))[0] == ["Date", "Amount"]
        m = client.get(f"/jobs/{job.id}/export?format=md", headers=A)
        assert m.headers["content-type"].startswith("text/markdown") and m.text.splitlines()[1] == "| --- | --- |"
        assert m.headers["content-disposition"].endswith("Statement%202026.md")


def test_export_filename_is_sanitised_and_non_ascii_safe(tmp_path):
    with system(tmp_path) as (client, store):
        names = {"ખાતાવહી ૨૦૨૬.pdf": "ખાતાવહી ૨૦૨૬.csv", 'a"b;c\r\nd.pdf': "abcd.csv", "..pdf": "export.csv", "noext": "noext.csv", "a.b.pdf": "a.b.csv"}
        for name, expected in names.items():
            r = client.get(f"/jobs/{done_job(store, name).id}/export?format=csv", headers=A)
            header = r.headers["content-disposition"]
            assert header.isascii() and header.startswith("attachment; filename*=UTF-8''"), name
            assert unquote(header.split("''", 1)[1]) == expected, name


def test_export_gujarati_survives_end_to_end(tmp_path):
    with system(tmp_path) as (client, store):
        job = done_job(store, rows=[{"date": "૦૭/૦૪/૨૦૨૬", "amount": "वेतन 2,13,530.00"}])
        assert csv_rows(client.get(f"/jobs/{job.id}/export?format=csv", headers=A))[1] == ["૦૭/૦૪/૨૦૨૬", "वेतन 2,13,530.00"]
        ws = load_workbook(io.BytesIO(client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A).content)).active
        assert [c.value for c in ws[2]] == ["૦૭/૦૪/૨૦૨૬", "वेतन 2,13,530.00"]


def test_export_renders_the_latest_revision(tmp_path):
    with system(tmp_path) as (client, store):
        job = done_job(store)
        store.save_result("tenant-a", job.id, JobResult(COLUMNS, [{"date": "edited", "amount": "1"}], [], revision=2))
        assert csv_rows(client.get(f"/jobs/{job.id}/export?format=csv", headers=A))[1:] == [["edited", "1"]]


def test_export_not_done_is_409_not_ready_and_failed_is_job_failed(tmp_path):
    with system(tmp_path) as (client, store):
        queued = store.create_job("tenant-a", "u@local", "q.pdf", b"%PDF")
        r = client.get(f"/jobs/{queued.id}/export?format=csv", headers=A)
        assert r.status_code == 409 and r.json() == {"code": "not_ready", "message": r.json()["message"], "retryable": True}
        failed = store.create_job("tenant-a", "u@local", "f.pdf", b"%PDF")
        finish(store, failed.id, "failed", "module_error", "ocr broke")
        assert client.get(f"/jobs/{failed.id}/export?format=csv", headers=A).json()["code"] == "job_failed"


def test_export_unknown_or_missing_format_is_422_invalid_request(tmp_path):
    with system(tmp_path) as (client, store):
        job = done_job(store)
        for query in ("?format=pdf", "?format=", "", "?format=XLSX"):
            r = client.get(f"/jobs/{job.id}/export{query}", headers=A)
            assert r.status_code == 422 and r.json() == {"code": "invalid_request", "message": r.json()["message"], "retryable": False}, query


def unreachable(*_, **__):
    raise httpx.ConnectError("connection refused")  # a real refused connect takes about 2 s on Windows


def test_export_module_down_or_not_configured_is_503_module_unavailable(tmp_path, monkeypatch):
    with system(tmp_path) as (client, store):
        job = done_job(store)
        monkeypatch.setattr(httpx, "post", unreachable)
        r = client.get(f"/jobs/{job.id}/export?format=csv", headers=A)
        assert r.status_code == 503 and r.json() == {"code": "module_unavailable", "message": r.json()["message"], "retryable": True}
    (tmp_path / "modules.yaml").write_text("modules: {}\n", encoding="utf-8")
    config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data2"), modules_file=str(tmp_path / "modules.yaml"), tokens=TOKENS, dev_login=True)
    with TestClient(create_app(config)) as client:
        job = done_job(client.app.state.store)
        assert client.get(f"/jobs/{job.id}/export?format=csv", headers=A).json()["code"] == "module_unavailable"


def test_export_refused_module_is_503(tmp_path):
    with serve_in_thread(create_stub("export", broken="wrong_version")) as bad, system(tmp_path, export_url=bad) as (client, store):
        r = client.get(f"/jobs/{done_job(store).id}/export?format=csv", headers=A)
        assert r.status_code == 503 and r.json()["code"] == "module_unavailable" and r.json()["retryable"] is True


def test_export_module_error_is_passed_through(tmp_path):
    app = create_export()

    @app.middleware("http")
    async def too_big(request, call_next):
        return JSONResponse({"code": "too_many_rows", "message": "too many", "retryable": False}, status_code=422)

    with serve_in_thread(app) as url, system(tmp_path, export_url=url) as (client, store):
        r = client.get(f"/jobs/{done_job(store).id}/export?format=csv", headers=A)
        assert r.status_code == 422 and r.json() == {"code": "too_many_rows", "message": "too many", "retryable": False}


def test_export_uses_policy_limits_when_policy_configured(tmp_path):
    policy = policy_app({"max_rows": 5, "watermark": "Trial: first 5 rows"})
    with system(tmp_path, policy) as (client, store):
        job = done_job(store)
        rows = csv_rows(client.get(f"/jobs/{job.id}/export?format=csv", headers=A))
        assert len(rows) == 1 + 5 + 1 and rows[-1] == ["Trial: first 5 rows", ""]  # header, five data rows, the mark
        ws = load_workbook(io.BytesIO(client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A).content)).active
        assert ws["A1"].value == "Trial: first 5 rows" and ws.max_row == 1 + 1 + 5
        assert policy.state.seen[0] == {"caller": {"client_id": "tenant-a", "user_id": "a@local", "ip": "testclient"},
                                        "action": "export"}  # TestClient's peer address


def test_demo_policy_caps_rows_and_watermarks_the_export_end_to_end(tmp_path, monkeypatch):
    from modules.policy_demo.app import create_app as create_policy
    monkeypatch.setenv("DEMO_EXPORT_MAX_ROWS", "3")
    with system(tmp_path, create_policy(str(tmp_path / "policy.db"))) as (client, store):
        job = done_job(store)
        rows = csv_rows(client.get(f"/jobs/{job.id}/export?format=csv", headers=A))
        assert rows[:4] == [["Date", "Amount"], *([r["date"], r["amount"]] for r in ROWS[:3])]
        assert len(rows) == 1 + 3 + 1 and "3 rows" in rows[-1][0]  # header, three data rows, the watermark
        ws = load_workbook(io.BytesIO(client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A).content)).active
        assert "free demo" in ws["A1"].value.lower() and ws.max_row == 1 + 1 + 3


def test_export_without_policy_has_no_limits(tmp_path):
    with system(tmp_path) as (client, store):
        assert len(csv_rows(client.get(f"/jobs/{done_job(store).id}/export?format=csv", headers=A))) == 1 + 8


def test_export_policy_without_limits_or_with_null_limits_is_unlimited(tmp_path):
    with system(tmp_path, policy_app({"max_rows": None, "max_pages": 3})) as (client, store):
        assert len(csv_rows(client.get(f"/jobs/{done_job(store).id}/export?format=csv", headers=A))) == 1 + 8


@pytest.mark.parametrize("reason, status", [("trial_exhausted", 402), ("export_not_allowed", 403)])
def test_export_policy_denial_returns_its_reason(tmp_path, reason, status):
    with system(tmp_path, policy_app({}, allow=False, reason=reason)) as (client, store):
        r = client.get(f"/jobs/{done_job(store).id}/export?format=csv", headers=A)
        assert r.status_code == status and r.json()["code"] == reason and r.json()["retryable"] is False


def test_export_policy_down_denies_with_503(tmp_path, monkeypatch):
    with system(tmp_path, policy_app({})) as (client, store):
        job = done_job(store)
        monkeypatch.setattr(httpx, "post", unreachable)
        r = client.get(f"/jobs/{job.id}/export?format=csv", headers=A)
        assert r.status_code == 503 and r.json()["code"] == "policy_unavailable" and r.json()["retryable"] is True


def test_cors_exposes_content_disposition(tmp_path):
    with system(tmp_path) as (client, store):
        job = done_job(store)
        r = client.get(f"/jobs/{job.id}/export?format=csv", headers={**A, "Origin": ORIGIN})
        assert r.headers["access-control-expose-headers"] == "Content-Disposition"
        assert r.headers["access-control-allow-origin"] == ORIGIN


DETAILS = [{"label": "Account Name", "value": "Mr. A B Example", "place": "before"}]


def test_xlsx_export_has_details_and_the_image(tmp_path):
    with system(tmp_path) as (client, store):
        job = done_job(store, details=DETAILS, images=[{"page": 1, "format": "png", "data": png()}])
        ws = load_workbook(io.BytesIO(client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A).content)).active
        cells = [[c.value for c in r] for r in ws.iter_rows()]
        assert ["Account Name", "Mr. A B Example"] in [r[:2] for r in cells] and len(ws._images) == 1


def test_csv_export_is_table_only(tmp_path):
    with system(tmp_path) as (client, store):
        job = done_job(store, details=DETAILS, images=[{"page": 1, "format": "png", "data": png()}])
        assert "Mr. A B Example" not in client.get(f"/jobs/{job.id}/export?format=csv", headers=A).text


def test_xlsx_with_the_most_pictures_fits_the_request(tmp_path):
    """20 pictures of 5 MB in all (the core's caps) reach the export module whole: nothing in between limits the request."""
    big = png() + b"\0" * (5 * 1024 * 1024 // 20 - len(png()) - 1)  # trailing bytes after IEND: still a readable PNG
    with system(tmp_path) as (client, store):
        job = done_job(store, images=[{"page": 1, "format": "png", "data": big + bytes([i])} for i in range(20)])
        r = client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A)
        assert r.status_code == 200 and len(load_workbook(io.BytesIO(r.content)).active._images) == 20
