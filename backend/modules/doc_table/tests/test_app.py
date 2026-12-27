"""Route tests of the doc_table module, plus the contract suite (`--kind document`) against the real app."""
import logging
import subprocess
import sys
from pathlib import Path

import pytest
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


def tiny_blocks(n: int) -> bytes:
    """A /parse body of `n` one-letter blocks: the shape that takes about ten times its bytes once decoded."""
    one = b'{"text":"a","bbox":[1.5,1.5,1.5,1.5]}'
    return b'{"ocr":{"pages":[{"page":1,"blocks":[' + b",".join([one] * n) + b']}]},"document_type":"table"}'


def test_a_body_over_the_byte_ceiling_is_refused_before_it_is_decoded(monkeypatch):
    import modules.doc_table.app as app_module
    monkeypatch.setattr(app_module, "MAX_BODY", 10_000)
    small = TestClient(app_module.create_app())
    response = small.post("/parse", content=tiny_blocks(400), headers={"Content-Type": "application/json"})
    assert response.status_code == 413  # from its Content-Length, as httpx sends it (the worker fails the job, no retry)
    chunked = small.post("/parse", content=iter([tiny_blocks(400)]), headers={"Content-Type": "application/json"})
    assert chunked.status_code == 413  # no Content-Length: the bytes are counted as they arrive


def test_blocks_are_counted_before_the_body_is_decoded(monkeypatch):
    """Audit finding 19: the block limit holds before json.loads and before any model is built."""
    import json
    from modules.doc_table import service
    monkeypatch.setattr(service, "MAX_BLOCKS", 50)  # with MAX_PAGES (1,000) the count allows about 1,050 objects
    body, real = tiny_blocks(2_000), json.loads
    monkeypatch.setattr(json, "loads", lambda s, *a, **k: pytest.fail("decoded") if len(s) == len(body) else real(s, *a, **k))
    response = client.post("/parse", content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == 422 and response.json()["code"] == "too_many_blocks"


def test_the_largest_ordinary_ocr_result_fits_the_ceilings():
    """20,000 blocks (the ocr module's limit) holding 1,000,000 Gujarati characters (its text limit) with real coordinates."""
    from modules.doc_table.app import read_parse_request
    from modules.doc_table.schemas import MAX_BODY
    block = {"text": "\u0a95" * 50, "bbox": [123.45678901234, 234.5678901234, 345.678901234, 456.78901234], "confidence": 0.987654321}
    ocr = {"pages": [{"page": p, "width": 595.0, "height": 842.0, "blocks": [block] * 400} for p in range(1, 51)]}
    import json
    body = json.dumps({"ocr": ocr, "document_type": "table"}, ensure_ascii=False, separators=(",", ":")).encode()  # as httpx sends it
    assert len(body) < MAX_BODY / 2
    assert sum(len(p.blocks) for p in read_parse_request(body).ocr.pages) == 20_000


def test_the_body_ceiling_is_a_setting_of_the_environment():
    env = {**__import__("os").environ, "DOC_TABLE_MAX_BODY_MB": "3"}
    code = "from modules.doc_table import schemas as s; print(s.MAX_BODY)"
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert out.stdout.split() == [str(3 * 1024 * 1024)], out.stderr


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
