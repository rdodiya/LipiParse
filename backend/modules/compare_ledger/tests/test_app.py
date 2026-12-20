"""Route tests of the compare_ledger module, plus the contract suite (`--kind compare`) against the real app."""
import logging
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from contracts.stubs import serve_in_thread
from modules.compare_ledger.app import create_app

BACKEND = Path(__file__).resolve().parents[3]
client = TestClient(create_app())


def post(body):
    return client.post("/compare", json=body)


def test_manifest():
    body = client.get("/manifest").json()
    assert body["name"] == "compare_ledger" and body["kind"] == "compare" and body["capabilities"] == ["ledger"]
    assert body["contract_version"] == "ca-extract/1" and client.get("/health").json() == {"status": "ok"}


def test_contract_suite_passes_against_the_real_module():
    with serve_in_thread(create_app()) as url:
        result = subprocess.run([sys.executable, "-m", "pytest", "contracts/tests", "--base-url", url, "--kind", "compare", "-q", "-p", "no:cacheprovider"],
                                cwd=BACKEND, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout[-2000:]


def test_compare_over_http_reads_strings_and_numbers():
    r = post({"ledger_1": {"rows": [{"date": "07/04/2026", "amount": "2,13,530.00", "narration": "\u0935\u0947\u0924\u0928"}]},
              "ledger_2": {"period": {"from": "2026-04-01", "to": "2026-04-30"}, "rows": [{"date": "2026-04-07", "amount": 213530}]}})
    assert r.status_code == 200
    body = r.json()
    assert len(body["matched"]) == 1 and body["matched"][0]["ledger_1"]["narration"] == "\u0935\u0947\u0924\u0928"
    assert body["matched"][0]["ledger_1"]["amount"] == "2,13,530.00" and body["matched"][0]["ledger_2"]["amount_value"] == "213530"
    assert body["warnings"] == []


def test_debit_credit_rows_over_http():
    r = post({"ledger_1": {"rows": [{"date": "07/04/2026", "debit": "1,000.00", "credit": ""}]}, "ledger_2": {"rows": [{"date": "07/04/2026", "amount": "-1000"}]}})
    assert len(r.json()["matched"]) == 1


def test_missing_or_malformed_requests_are_invalid_request_and_never_echoed():
    secret = "SECRET-NARRATION-9931"
    bad = [{}, {"ledger_1": {"rows": []}}, {"ledger_1": {"rows": "x"}, "ledger_2": {"rows": []}},
           {"ledger_1": {"rows": [{"amount": 1, "narration": secret}]}, "ledger_2": {"rows": []}},  # no date
           {"ledger_1": {"rows": [{"date": "01/04/2026", "amount": True, "narration": secret}]}, "ledger_2": {"rows": []}},  # a bool is not an amount
           {"ledger_1": {"rows": [{"date": "01/04/2026", "amount": [1], "narration": secret}]}, "ledger_2": {"rows": []}},
           {"ledger_1": {"rows": [], "period": {"from": "2026-04-30", "to": "2026-04-01"}}, "ledger_2": {"rows": []}},  # ends before it starts
           {"ledger_1": {"rows": [], "period": {"from": "2026-02-31", "to": "2026-03-01"}}, "ledger_2": {"rows": []}},
           {"ledger_1": {"rows": [], "period": {"from": "2026-04-01"}}, "ledger_2": {"rows": []}}]
    for body in bad:
        r = post(body)
        assert r.status_code == 422 and r.json() == {"code": "invalid_request", "message": r.json()["message"], "retryable": False}, body
        assert secret not in r.text
    assert client.post("/compare", content=b"not json", headers={"Content-Type": "application/json"}).json()["code"] == "invalid_request"


def test_too_many_rows_over_http(monkeypatch):
    from modules.compare_ledger import service
    monkeypatch.setattr(service, "MAX_ROWS", 2)
    r = post({"ledger_1": {"rows": [{"date": "01/04/2026", "amount": 1}] * 3}, "ledger_2": {"rows": []}})
    assert r.status_code == 422 and r.json() == {"code": "too_many_rows", "message": r.json()["message"], "retryable": False}


def test_nothing_from_the_document_reaches_the_logs(caplog):
    secret = "SECRET-NARRATION-4417"
    with caplog.at_level(logging.DEBUG):
        post({"ledger_1": {"rows": [{"date": "01/04/2026", "amount": 5, "narration": secret}]}, "ledger_2": {"rows": [{"date": "01/04/2026", "amount": 6, "narration": secret}]}})
        post({"ledger_1": {"rows": [{"date": "x", "amount": [], "narration": secret}]}, "ledger_2": {"rows": []}})
    assert secret not in caplog.text
