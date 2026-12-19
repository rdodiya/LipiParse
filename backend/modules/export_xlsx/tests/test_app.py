"""Route tests of the export_xlsx module, plus the contract suite (`--kind export`) against the real app."""
import io
import logging
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from contracts.stubs import serve_in_thread
from modules.export_xlsx.app import create_app

BACKEND = Path(__file__).resolve().parents[3]
client = TestClient(create_app())
COLUMNS = [{"field": "date", "header": "Date"}, {"field": "amount", "header": "Amount"}]
ROWS = [{"date": f"2026-04-{d:02d}", "amount": f"{d},000.00"} for d in range(1, 9)]


def render(fmt, rows=ROWS, columns=COLUMNS, **options):
    return client.post("/render", json={"rows": rows, "columns": columns, "format": fmt, "options": options})


def test_manifest():
    body = client.get("/manifest").json()
    assert body["name"] == "export_xlsx" and body["kind"] == "export" and body["capabilities"] == ["xlsx", "csv", "md"]


def test_content_types_and_a_real_workbook():
    assert "spreadsheetml.sheet" in render("xlsx").headers["content-type"]
    assert render("csv").headers["content-type"].startswith("text/csv")
    assert render("md").headers["content-type"].startswith("text/markdown")
    ws = load_workbook(io.BytesIO(render("xlsx").content)).active
    assert ws["B2"].value == "1,000.00" and ws.max_row == 9


def test_options_are_optional_and_max_rows_over_http():
    assert client.post("/render", json={"rows": ROWS, "columns": COLUMNS, "format": "csv"}).status_code == 200
    assert len(render("csv", max_rows=5).content.decode("utf-8-sig").strip().splitlines()) == 6


def test_unsupported_format_is_unsupported_format():
    response = render("pdf")
    assert response.status_code == 422
    assert response.json() == {"code": "unsupported_format", "message": response.json()["message"], "retryable": False}


def test_too_many_rows_is_a_non_retryable_422():
    response = render("csv", [{}] * 50_001)
    assert response.status_code == 422 and response.json()["code"] == "too_many_rows" and response.json()["retryable"] is False


def test_request_missing_fields_or_bad_options_is_invalid_request():
    for body in [{}, {"rows": [], "columns": []}, {"rows": [], "columns": [{"field": "", "header": "x"}], "format": "csv"},
                 {"rows": [], "columns": [], "format": "csv", "options": {"max_rows": -1}},
                 {"rows": [{"a": ["no"]}], "columns": [], "format": "csv"}]:
        response = client.post("/render", json=body)
        assert response.status_code == 422 and response.json()["code"] == "invalid_request", body
        assert response.json()["retryable"] is False


def test_no_document_content_in_responses_or_logs(caplog):
    with caplog.at_level(logging.DEBUG):
        bad = client.post("/render", json={"rows": [{"a": "SECRET-ROW"}], "columns": [{"field": 1, "header": "SECRET"}], "format": "csv"})
        render("pdf", [{"date": "SECRET-ROW"}])
        render("csv", [{"date": "SECRET-ROW"}] * 50_001)
    assert "SECRET" not in caplog.text and "SECRET" not in bad.text


def test_unknown_route_uses_error_shape():
    response = client.get("/nope")
    assert response.status_code == 404 and set(response.json()) == {"code", "message", "retryable"}


def test_contract_suite_passes_against_the_real_module():
    with serve_in_thread(create_app()) as url:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "contracts/tests", "--base-url", url, "--kind", "export", "-q", "-p", "no:cacheprovider"],
            cwd=BACKEND, capture_output=True, text=True, timeout=180,
        )
    assert result.returncode == 0, result.stdout[-2000:]
