"""Route tests of the doc_table module, plus the contract suite (`--kind document`) against the real app."""
import logging
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from contracts.stubs import serve_in_thread
from modules.doc_table.app import create_app
from modules.doc_table.tests import samples as s

BACKEND = Path(__file__).resolve().parents[3]
client = TestClient(create_app())


def parse(ocr, document_type="table"):
    return client.post("/parse", json={"ocr": ocr, "document_type": document_type})


def test_manifest():
    body = client.get("/manifest").json()
    assert body["name"] == "doc_table" and body["kind"] == "document" and body["capabilities"] == ["table"]


def test_parse_returns_details_that_validate_against_the_result_model():
    from modules.doc_table.schemas import ParseResult
    body = parse(one_page_with_details()).json()
    assert isinstance(body["details"], list) and body["details"]
    assert ParseResult(**body).details[0].place == "before"


def one_page_with_details():
    return s.ocr(s.page(1, s.detail_block(20) + s.statement_page()["blocks"]))


def test_parse_then_validate_round_trip_as_the_core_calls_it():
    parsed = parse(s.statement_with_title()).json()
    assert [c["field"] for c in parsed["columns"]] == ["date", "narration", "amount"] and len(parsed["rows"]) == 4
    checks = client.post("/validate", json={**parsed, "document_type": "table"}).json()["checks"]
    assert all(c["ok"] for c in checks)


def test_validate_reports_a_ragged_row_over_http():
    body = {"columns": [{"field": "a", "header": "A"}, {"field": "b", "header": "B"}], "rows": [{"a": "1", "b": "2"}, {"a": "3"}]}
    failed = [c for c in client.post("/validate", json=body).json()["checks"] if not c["ok"]]
    assert [(c["row"], c["field"]) for c in failed] == [(1, "b")]


def test_unknown_document_type_is_unsupported_document_type():
    response = parse(s.ocr(s.statement_page()), "gst_return")
    assert response.status_code == 422
    assert response.json() == {"code": "unsupported_document_type", "message": response.json()["message"], "retryable": False}


def test_request_missing_fields_is_invalid_request():
    for path, body in [("/parse", {"document_type": "table"}), ("/parse", {"ocr": {}, "document_type": "table"}),
                       ("/validate", {"columns": []}), ("/validate", {"rows": []})]:
        response = client.post(path, json=body)
        assert response.status_code == 422 and response.json()["code"] == "invalid_request", (path, body)
        assert response.json()["retryable"] is False


def test_bad_bbox_is_invalid_request_and_the_message_has_no_content():
    bad = s.ocr(s.page(1, [{"text": "SECRET-TEXT", "bbox": [1, 2, 3]}]))
    response = parse(bad)
    assert response.status_code == 422 and response.json()["code"] == "invalid_request"
    assert "SECRET" not in response.text


def test_no_document_content_in_logs(caplog):
    with caplog.at_level(logging.DEBUG):
        parse(s.ocr(s.page(1, [s.block("SECRET-TEXT", 40, 10), s.block("SECRET-TEXT", 200, 10), s.block("SECRET-ROW", 40, 30)])))
        parse(s.ocr(s.page(1, [{"text": "SECRET-TEXT", "bbox": [1]}])))
    assert "SECRET" not in caplog.text


def test_unknown_route_uses_error_shape():
    response = client.get("/nope")
    assert response.status_code == 404 and set(response.json()) == {"code", "message", "retryable"}


def test_contract_suite_passes_against_the_real_module():
    with serve_in_thread(create_app()) as url:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "contracts/tests", "--base-url", url, "--kind", "document", "-q", "-p", "no:cacheprovider"],
            cwd=BACKEND, capture_output=True, text=True, timeout=180,
        )
    assert result.returncode == 0, result.stdout[-2000:]
