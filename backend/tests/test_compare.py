"""POST /compare (Task B14): two finished jobs of the caller's tenant, their latest revisions, compared by the `compare` module
over HTTP. Tenant scoping, job state, column detection, policy and the module being down."""
import contextlib

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from contracts.stubs import create_stub, serve_in_thread
from tests.jobstate import finish
from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config
from core.jobs import ApiError
from core.results import JobResult
from core.routes_compare import pick_columns
from modules.compare_ledger import service
from modules.compare_ledger.app import create_app as create_compare
from modules.doc_table.app import create_app as create_document

ORIGIN = "http://localhost:3000"
TOKENS = {"token-a": ("tenant-a", "a@local"), "token-b": ("tenant-b", "b@local")}
A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}
COLUMNS = [{"field": "date", "header": "Date"}, {"field": "narration", "header": "Narration"}, {"field": "amount", "header": "Amount"}]
ROWS_1 = [{"date": "01/04/2026", "narration": "Salary credit", "amount": "2,13,530.00"},
          {"date": "02/04/2026", "narration": "Rent paid", "amount": "(1,000.00)"},
          {"date": "03/04/2026", "narration": "Cash deposit", "amount": "500.00"},
          {"date": "05/04/2026", "narration": "\u0aad\u0abe\u0aa1\u0ac1\u0a82", "amount": "75.00"}]
ROWS_2 = [{"date": "01-Apr-2026", "narration": "SALARY CREDIT", "amount": 213530},
          {"date": "2026-04-02", "narration": "Rent paid", "amount": "-1,000.00"},
          {"date": "03/04/2026", "narration": "Cash deposit", "amount": "550.00"},
          {"date": "09/04/2026", "narration": "\u0935\u0947\u0924\u0928", "amount": "10.00"}]


def policy_app(allow: bool = True, reason: str | None = None) -> FastAPI:
    app = create_stub("policy")
    app.router.routes = [r for r in app.router.routes if getattr(r, "path", None) != "/authorize"]
    seen = app.state.seen = []

    @app.post("/authorize")
    async def authorize(request: Request):
        seen.append(await request.json())
        return {"allow": allow, "reason": reason, "limits": {}}

    return app


@contextlib.contextmanager
def system(tmp_path, compare_url: str | None = "real", policy=None):
    """The real compare and doc_table modules, an optional policy stub, a core app; yields (client, store)."""
    with contextlib.ExitStack() as stack:
        modules = f"  document.table: {stack.enter_context(serve_in_thread(create_document()))}\n"
        if compare_url == "real":
            compare_url = stack.enter_context(serve_in_thread(create_compare()))
        if compare_url:
            modules += f"  compare: {compare_url}\n"
        if policy is not None:
            modules += f"  policy: {stack.enter_context(serve_in_thread(policy))}\n"
        (tmp_path / "modules.yaml").write_text(f"modules:\n{modules}pipelines:\n  table: [document.table]\n", encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "modules.yaml"), tokens=TOKENS, dev_login=True)
        with TestClient(create_app(config)) as client:
            yield client, client.app.state.store


def done_job(store, rows, columns=COLUMNS, tenant="tenant-a", name="ledger.pdf", checks=None):
    job = store.create_job(tenant, "u@local", name, b"%PDF-1.4 test")
    store.save_result(tenant, job.id, JobResult(columns, rows, checks or []))
    finish(store, job.id, "done")
    return job


def compare(client, j1, j2, headers=A):
    return client.post("/compare", json={"job_id_1": j1.id if hasattr(j1, "id") else j1, "job_id_2": j2.id if hasattr(j2, "id") else j2}, headers=headers)


# ---- the happy path and the frontend's shape ----------------------------------------------------------------------------

def test_compare_four_buckets_in_the_frontend_shape(tmp_path):
    with system(tmp_path) as (client, store):
        r = compare(client, done_job(store, ROWS_1), done_job(store, ROWS_2))
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(body) == {"matched", "only_in_1", "only_in_2", "amount_differs", "period_mismatch", "warnings"}
        assert body["matched"] == [{"date": "01/04/2026", "narration": "Salary credit", "amount": 213530},
                                   {"date": "02/04/2026", "narration": "Rent paid", "amount": -1000}]
        assert body["amount_differs"] == [{"date": "03/04/2026", "narration": "Cash deposit", "amount_1": 500, "amount_2": 550}]
        assert body["only_in_1"] == [{"date": "05/04/2026", "narration": "\u0aad\u0abe\u0aa1\u0ac1\u0a82", "amount": 75}]  # Gujarati, verbatim
        assert body["only_in_2"] == [{"date": "09/04/2026", "narration": "\u0935\u0947\u0924\u0928", "amount": 10}]  # Hindi, verbatim
        assert body["period_mismatch"] is False and body["warnings"] == []


def test_compare_needs_a_token_and_a_valid_body(tmp_path):
    with system(tmp_path) as (client, store):
        j = done_job(store, ROWS_1)
        assert client.post("/compare", json={"job_id_1": j.id, "job_id_2": "x"}).status_code == 401
        for body in [{}, {"job_id_1": j.id}, {"job_id_1": j.id, "job_id_2": 5}, {"job_id_1": None, "job_id_2": j.id}]:
            assert client.post("/compare", json=body, headers=A).status_code == 422, body
        assert client.post("/compare", content=b"nope", headers={**A, "Content-Type": "application/json"}).status_code == 422


# ---- tenancy, state, same job twice ------------------------------------------------------------------------------------

def test_other_tenants_or_unknown_jobs_are_404_not_found_whichever_id(tmp_path):
    with system(tmp_path) as (client, store):
        mine, mine2, theirs = done_job(store, ROWS_1), done_job(store, ROWS_2), done_job(store, ROWS_2, tenant="tenant-b")
        assert compare(client, mine, mine2).status_code == 200
        answers = [compare(client, mine, theirs), compare(client, theirs, mine), compare(client, mine, "no-such-job"), compare(client, "no-such-job", mine),
                   compare(client, theirs, "no-such-job")]
        assert {(r.status_code, r.json()["code"], r.json()["message"]) for r in answers} == {(404, "not_found", "No such job.")}  # one answer: never says which
        assert compare(client, mine, theirs, headers=B).status_code == 404 and compare(client, theirs, mine, headers=B).status_code == 404


def test_not_ready_and_failed_jobs_are_409(tmp_path):
    with system(tmp_path) as (client, store):
        ok = done_job(store, ROWS_1)
        queued = store.create_job("tenant-a", "u@local", "q.pdf", b"%PDF")
        r = compare(client, ok, queued)
        assert r.status_code == 409 and r.json() == {"code": "not_ready", "message": r.json()["message"], "retryable": True}
        failed = store.create_job("tenant-a", "u@local", "f.pdf", b"%PDF")
        finish(store, failed.id, "failed", "module_error", "ocr broke")
        r = compare(client, failed, ok)
        assert r.status_code == 409 and r.json()["code"] == "job_failed" and r.json()["retryable"] is False


def test_the_same_job_twice_is_422_invalid_request(tmp_path):
    with system(tmp_path) as (client, store):
        j = done_job(store, ROWS_1)
        r = compare(client, j, j)
        assert r.status_code == 422 and r.json() == {"code": "invalid_request", "message": r.json()["message"], "retryable": False}


# ---- revisions ---------------------------------------------------------------------------------------------------------

def test_compare_uses_the_latest_revision(tmp_path):
    with system(tmp_path) as (client, store):
        j1, j2 = done_job(store, ROWS_1), done_job(store, ROWS_2)
        assert len(compare(client, j1, j2).json()["matched"]) == 2
        edited = [{**r, "amount": "999.00"} if r["date"] == "02/04/2026" else r for r in ROWS_1]
        patch = client.patch(f"/jobs/{j1.id}/result", json={"base_revision": 1, "rows": edited}, headers=A)
        assert patch.status_code == 200, patch.text
        body = compare(client, j1, j2).json()
        assert len(body["matched"]) == 1
        assert {"date": "02/04/2026", "narration": "Rent paid", "amount_1": 999, "amount_2": -1000} in body["amount_differs"]


# ---- columns -----------------------------------------------------------------------------------------------------------

def test_debit_and_credit_columns_become_one_signed_amount(tmp_path):
    cols = [{"field": "c1", "header": "Txn Date"}, {"field": "c2", "header": "Particulars"}, {"field": "c3", "header": "Debit"},
            {"field": "c4", "header": "Credit"}, {"field": "c5", "header": "Balance"}]
    rows = [{"c1": "01/04/2026", "c2": "Rent", "c3": "1,000.00", "c4": "", "c5": "9,000.00"},
            {"c1": "02/04/2026", "c2": "Salary", "c3": "", "c4": "2,50,000.00", "c5": "2,59,000.00"},
            {"c1": "", "c2": "wrapped narration line", "c3": "", "c4": "", "c5": ""}]  # a continuation line is not an entry
    with system(tmp_path) as (client, store):
        body = compare(client, done_job(store, rows, cols), done_job(store, [{"date": "01/04/2026", "narration": "Rent", "amount": "(1,000.00)"}])).json()
        assert body["matched"] == [{"date": "01/04/2026", "narration": "Rent", "amount": -1000}]
        assert body["only_in_1"] == [{"date": "02/04/2026", "narration": "Salary", "amount": 250000}]


def test_a_table_without_date_or_amount_columns_is_422_unsupported_table(tmp_path):
    with system(tmp_path) as (client, store):
        ok = done_job(store, ROWS_1)
        for cols in ([{"field": "a", "header": "Item"}, {"field": "b", "header": "Qty"}],
                     [{"field": "a", "header": "Date"}, {"field": "b", "header": "Narration"}],  # no amount
                     [{"field": "a", "header": "Amount"}, {"field": "b", "header": "Narration"}],  # no date
                     [{"field": "a", "header": "Date"}, {"field": "b", "header": "Debit"}]):  # a lone debit column
            r = compare(client, ok, done_job(store, [{"a": "x"}], cols))
            assert r.status_code == 422 and r.json()["code"] == "unsupported_table" and r.json()["retryable"] is False, cols
            assert "date" in r.json()["message"].lower()


@pytest.mark.parametrize("headers, expected", [
    (["Date", "Narration", "Amount"], {"date": 0, "narration": 1, "amount": 2}),
    (["Value Date", "Txn Date", "Description", "Amount"], {"date": 1, "narration": 2, "amount": 3}),
    (["Date", "Particulars", "Withdrawals", "Deposits", "Balance"], {"date": 0, "narration": 1, "debit": 2, "credit": 3}),
    (["DATE", "DESCRIPTION", "DR", "CR"], {"date": 0, "narration": 1, "debit": 2, "credit": 3}),
    (["Date", "Details", "Amount (Dr/Cr)", "Balance"], {"date": 0, "narration": 1, "amount": 2}),
    (["Date", "Debit Amount", "Credit Amount"], {"date": 0, "debit": 1, "credit": 2}),
    (["Date", "Narration", "Debit", "Credit", "Amount"], {"date": 0, "narration": 1, "debit": 2, "credit": 3}),  # both kinds: debit and credit win
    (["\u0924\u093e\u0930\u0940\u0916", "\u0935\u093f\u0935\u0930\u0923", "\u0930\u0915\u092e"], {"date": 0, "narration": 1, "amount": 2}),  # Hindi
    (["\u0924\u093e\u0930\u0940\u0916", "\u0935\u093f\u0935\u0930\u0923", "\u0921\u0947\u092c\u093f\u091f", "\u0915\u094d\u0930\u0947\u0921\u093f\u091f"], {"date": 0, "narration": 1, "debit": 2, "credit": 3}),
    (["\u0924\u093e\u0930\u0940\u0916", "\u0935\u093f\u0935\u0930\u0923", "\u0928\u093e\u092e\u0947", "\u091c\u092e\u093e"], {"date": 0, "narration": 1, "debit": 2, "credit": 3}),  # naame / jama
    (["\u0aa4\u0abe\u0ab0\u0ac0\u0a96", "\u0ab5\u0abf\u0a97\u0aa4", "\u0ab0\u0a95\u0aae"], {"date": 0, "narration": 1, "amount": 2}),  # Gujarati
    (["\u0aa4\u0abe\u0ab0\u0ac0\u0a96", "\u0ab5\u0abf\u0a97\u0aa4", "\u0a89\u0aa7\u0abe\u0ab0", "\u0a9c\u0aae\u0abe"], {"date": 0, "narration": 1, "debit": 2, "credit": 3}),  # udhaar / jama
    (["Date", "Amount"], {"date": 0, "amount": 1}),  # narration is optional
])
def test_pick_columns_by_header_text(headers, expected):
    columns = [{"field": f"f{i}", "header": h} for i, h in enumerate(headers)]
    assert pick_columns(columns) == {role: f"f{i}" for role, i in expected.items()}


@pytest.mark.parametrize("headers", [["Item", "Qty"], ["Date", "Narration"], ["Amount"], ["Date", "Debit"], ["Date", "Credit"], []])
def test_pick_columns_refuses_to_guess(headers):
    with pytest.raises(ApiError) as e:
        pick_columns([{"field": f"f{i}", "header": h} for i, h in enumerate(headers)])
    assert e.value.status == 422 and e.value.code == "unsupported_table" and e.value.retryable is False


# ---- the module and the policy ----------------------------------------------------------------------------------------

def test_module_down_or_not_configured_is_503_module_unavailable(tmp_path):
    for url in ("http://127.0.0.1:9", None):  # nothing listens on port 9; no compare module in modules.yaml
        with system(tmp_path, compare_url=url) as (client, store):
            r = compare(client, done_job(store, ROWS_1), done_job(store, ROWS_2))
            assert r.status_code == 503 and r.json() == {"code": "module_unavailable", "message": r.json()["message"], "retryable": True}


def test_module_refusal_is_passed_on_not_retryable(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "MAX_ROWS", 2)
    with system(tmp_path) as (client, store):
        r = compare(client, done_job(store, ROWS_1), done_job(store, ROWS_2))
        assert r.status_code == 422 and r.json()["code"] == "too_many_rows" and r.json()["retryable"] is False


def test_policy_is_asked_for_compare_and_a_denial_maps_to_its_code(tmp_path):
    allow = policy_app()
    with system(tmp_path, policy=allow) as (client, store):
        assert compare(client, done_job(store, ROWS_1), done_job(store, ROWS_2)).status_code == 200
        assert [s["action"] for s in allow.state.seen] == ["compare"] and allow.state.seen[0]["caller"]["client_id"] == "tenant-a"
    for reason, status in (("trial_exhausted", 402), ("some_other_reason", 403)):
        with system(tmp_path, policy=policy_app(False, reason)) as (client, store):
            r = compare(client, done_job(store, ROWS_1), done_job(store, ROWS_2))
            assert r.status_code == status and r.json()["code"] == reason, reason


def test_a_declared_period_in_the_results_checks_reaches_the_module(tmp_path):
    april = {"id": "period", "ok": True, "message": "Statement period", "period": {"from": "2026-04-01", "to": "2026-04-30"}}
    may = {**april, "period": {"from": "2026-05-01", "to": "2026-05-31"}}
    with system(tmp_path) as (client, store):
        body = compare(client, done_job(store, ROWS_1, checks=[april]), done_job(store, ROWS_2, checks=[may])).json()
        assert body["period_mismatch"] is True and [w["code"] for w in body["warnings"]][0] == "period_mismatch"
        same = compare(client, done_job(store, ROWS_1, checks=[april]), done_job(store, ROWS_2, checks=[april])).json()
        assert same["period_mismatch"] is False
        junk = {"id": "p", "ok": True, "message": "x", "period": {"from": "nonsense", "to": 5}}  # an unreadable period is ignored, not an error
        assert compare(client, done_job(store, ROWS_1, checks=[junk]), done_job(store, ROWS_2)).status_code == 200


def test_nothing_from_the_ledgers_is_logged(tmp_path, caplog):
    secret = "SECRET-NARRATION-5521"
    with system(tmp_path) as (client, store):
        rows = [{"date": "01/04/2026", "narration": secret, "amount": "1.00"}]
        with caplog.at_level("DEBUG"):
            compare(client, done_job(store, rows), done_job(store, rows))
            compare(client, done_job(store, rows), done_job(store, [{"a": secret}], [{"field": "a", "header": secret}]))
    assert secret not in caplog.text
